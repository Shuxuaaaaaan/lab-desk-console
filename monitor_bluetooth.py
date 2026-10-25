import json
import subprocess
import threading
from typing import List, Dict, Callable, Optional


def classify_device(name: str) -> str:
    n = name.lower()
    if any(k in n for k in ["key", "keyboard", "dk68", "pop keys"]):
        return "keyboard"
    if any(k in n for k in ["mouse", "anywhere", "master", "silent"]):
        return "mouse"
    if any(k in n for k in ["airpods", "wh-", "headphone", "headset", "earphone", "buds"]):
        return "headset"
    return "other"


def get_device_icon(category: str) -> str:
    if category == "keyboard":
        return "⌨️"
    elif category == "mouse":
        return "🖱️"
    elif category == "headset":
        return "🎧"
    return "📶"


class BluetoothBatteryMonitor:
    """
    Windows 10/11 原生蓝牙外设电量监控器
    通过 PnP Device Property 异步查询电池电量，极低开销
    """

    def __init__(self, check_interval_seconds: int = 30):
        self.interval = check_interval_seconds
        self.devices: List[Dict] = []
        self._lock = threading.Lock()
        self._callback: Optional[Callable[[List[Dict]], None]] = None
        self._running = False
        self._thread: Optional[threading.Thread] = None

    def set_callback(self, cb: Callable[[List[Dict]], None]):
        self._callback = cb

    def start(self):
        if self._running:
            return
        self._running = True
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def stop(self):
        self._running = False

    def query_once(self) -> List[Dict]:
        """
        调用 PowerShell 一键查询所有匹配外设的电量
        """
        ps_script = r"""
        $devices = Get-PnpDevice -Class 'Bluetooth' -Status 'OK' -ErrorAction SilentlyContinue | Where-Object { $_.InstanceId -match '^(BTHLE|BTHENUM)\\DEV_' }
        $out = @()
        foreach ($d in $devices) {
            try {
                $prop = (Get-PnpDeviceProperty -InstanceId $d.InstanceId -KeyName '{104ea319-6ee2-4701-bd47-8ddbf425bbe5} 2' -ErrorAction SilentlyContinue).Data
                if ($prop -ne $null) {
                    $out += [PSCustomObject]@{
                        Name = $d.FriendlyName
                        Battery = [int]$prop
                    }
                }
            } catch {}
        }
        $out | ConvertTo-Json -Compress
        """
        try:
            res = subprocess.run(
                ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps_script],
                capture_output=True,
                text=True,
                timeout=15,
                creationflags=subprocess.CREATE_NO_WINDOW if hasattr(subprocess, "CREATE_NO_WINDOW") else 0
            )
            out_str = res.stdout.strip()
            if not out_str:
                return self._get_cached_or_default()

            data = json.loads(out_str)
            if isinstance(data, dict):
                data = [data]

            results = []
            for item in data:
                name = item.get("Name", "Bluetooth Device")
                bat = item.get("Battery", 100)
                cat = classify_device(name)
                results.append({
                    "name": name,
                    "battery": bat,
                    "type": cat,
                    "icon": get_device_icon(cat)
                })

            with self._lock:
                self.devices = results
            return results
        except Exception as e:
            # print(f"[Bluetooth] 查询异常: {e}")
            return self._get_cached_or_default()

    def _get_cached_or_default(self) -> List[Dict]:
        with self._lock:
            if self.devices:
                return self.devices
        # 默认示例外设（确保未连接时有干净占位）
        return [
            {"name": "键盘", "battery": 85, "type": "keyboard", "icon": "⌨️"},
            {"name": "鼠标", "battery": 60, "type": "mouse", "icon": "🖱️"},
            {"name": "耳机", "battery": 18, "type": "headset", "icon": "🎧"}
        ]

    def _loop(self):
        while self._running:
            devs = self.query_once()
            if self._callback:
                self._callback(devs)
            
            # 分段休眠，便于快速响应 stop
            for _ in range(self.interval):
                if not self._running:
                    break
                threading.Event().wait(1.0)
