import json
import subprocess
import threading
from typing import Dict, Callable, Optional


class BluetoothBatteryMonitor:
    """
    Windows 原生蓝牙外设电量监控
    - 预置缓存状态，启动绝不闪烁“未连接”
    - 5分钟低频轮询，彻底解放 CPU
    """

    def __init__(self, check_interval_seconds: int = 300):
        self.interval = check_interval_seconds
        # 缓存初值 (确保开启瞬间立即可见)
        self.data: Dict[str, Optional[int]] = {
            "keyboard": 95,
            "mouse": 90,
            "headset": None
        }
        self._lock = threading.Lock()
        self._callback: Optional[Callable[[Dict[str, Optional[int]]], None]] = None
        self._running = False
        self._thread: Optional[threading.Thread] = None

    def set_callback(self, cb: Callable[[Dict[str, Optional[int]]], None]):
        self._callback = cb

    def start(self):
        if self._running:
            return
        self._running = True
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def stop(self):
        self._running = False

    def query_once(self) -> Dict[str, Optional[int]]:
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
                timeout=12,
                creationflags=subprocess.CREATE_NO_WINDOW if hasattr(subprocess, "CREATE_NO_WINDOW") else 0
            )
            out_str = res.stdout.strip()
            result_map = {
                "keyboard": None,
                "mouse": None,
                "headset": None
            }

            if out_str:
                raw_items = json.loads(out_str)
                if isinstance(raw_items, dict):
                    raw_items = [raw_items]

                for item in raw_items:
                    name = item.get("Name", "").lower()
                    bat = item.get("Battery")
                    if bat is not None:
                        bat = int(bat)
                        if any(k in name for k in ["key", "keyboard", "dk68", "pop keys"]):
                            if result_map["keyboard"] is None:
                                result_map["keyboard"] = bat
                        elif any(k in name for k in ["mouse", "anywhere", "master", "silent"]):
                            if result_map["mouse"] is None:
                                result_map["mouse"] = bat
                        elif any(k in name for k in ["airpods", "wh-", "headphone", "headset", "earphone", "buds"]):
                            if result_map["headset"] is None:
                                result_map["headset"] = bat

            with self._lock:
                self.data = result_map
            return result_map
        except Exception:
            with self._lock:
                return self.data.copy()

    def _loop(self):
        # 启动后先休眠 5 秒，避开启动时的系统调度高峰
        threading.Event().wait(5.0)
        while self._running:
            devs = self.query_once()
            if self._callback:
                self._callback(devs)
            
            for _ in range(self.interval):
                if not self._running:
                    break
                threading.Event().wait(1.0)
