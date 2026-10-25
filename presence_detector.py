import time
import subprocess
import threading
from typing import Callable, Optional


class PresenceDetector:
    """
    手机在场判定引擎
    双轨探测：局域网 ICMP 探测 + Windows 本机蓝牙连接探测
    """

    def __init__(self, phone_ip: str = "192.168.31.50", phone_bt_name: str = "iPhone",
                 check_interval: int = 15, away_timeout: int = 180):
        self.phone_ip = phone_ip
        self.phone_bt_name = phone_bt_name
        self.check_interval = check_interval
        self.away_timeout = away_timeout

        self.is_present = True
        self.last_seen_time = time.time()
        
        self._callback: Optional[Callable[[bool], None]] = None
        self._running = False
        self._thread: Optional[threading.Thread] = None
        self._lock = threading.Lock()

    def update_config(self, phone_ip: str, phone_bt_name: str, away_timeout: int):
        with self._lock:
            self.phone_ip = phone_ip
            self.phone_bt_name = phone_bt_name
            self.away_timeout = away_timeout

    def set_callback(self, cb: Callable[[bool], None]):
        self._callback = cb

    def start(self):
        if self._running:
            return
        self._running = True
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def stop(self):
        self._running = False

    def check_presence_once(self) -> bool:
        # 1. 尝试局域网 ICMP Ping (单次超时 800ms)
        if self.phone_ip and self.phone_ip != "192.168.31.50":
            try:
                cmd = ["ping", "-n", "1", "-w", "800", self.phone_ip]
                res = subprocess.run(
                    cmd,
                    capture_output=True,
                    timeout=2.0,
                    creationflags=subprocess.CREATE_NO_WINDOW if hasattr(subprocess, "CREATE_NO_WINDOW") else 0
                )
                if res.returncode == 0:
                    return True
            except Exception:
                pass

        # 2. 尝试检查本机蓝牙是否与该手机配对且处于活跃态
        if self.phone_bt_name:
            try:
                # 快速检查 PnpDevice 中是否存在已连接的手机
                ps_cmd = f"Get-PnpDevice -Class 'Bluetooth' -Status 'OK' -ErrorAction SilentlyContinue | Where-Object {{ $_.FriendlyName -match '{self.phone_bt_name}' }} | Select-Object -First 1"
                res = subprocess.run(
                    ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps_cmd],
                    capture_output=True,
                    text=True,
                    timeout=5.0,
                    creationflags=subprocess.CREATE_NO_WINDOW if hasattr(subprocess, "CREATE_NO_WINDOW") else 0
                )
                if res.stdout.strip():
                    return True
            except Exception:
                pass

        return False

    def _loop(self):
        while self._running:
            detected = self.check_presence_once()
            now = time.time()
            old_present = self.is_present

            if detected:
                self.last_seen_time = now
                self.is_present = True
            else:
                # 判定是否超时离座
                if (now - self.last_seen_time) > self.away_timeout:
                    self.is_present = False

            if old_present != self.is_present and self._callback:
                self._callback(self.is_present)

            for _ in range(self.check_interval):
                if not self._running:
                    break
                threading.Event().wait(1.0)
