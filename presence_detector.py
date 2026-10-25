import time
import socket
import subprocess
import threading
from typing import Callable, Optional


class PresenceDetector:
    """
    手机在场判定引擎
    采用原生 ICMP Ping 轻量探测，支持手动确认「在座免打扰/延后检测」
    """

    def __init__(self, phone_ip: str = "192.168.31.50", phone_bt_name: str = "iPhone",
                 check_interval: int = 15, away_timeout: int = 180):
        self.phone_ip = phone_ip
        self.phone_bt_name = phone_bt_name
        self.check_interval = check_interval
        self.away_timeout = away_timeout

        self.is_present = True
        self.last_seen_time = time.time()
        self.snooze_until = 0.0  # 免打扰截止时间戳

        self._callback: Optional[Callable[[bool], None]] = None
        self._running = False
        self._thread: Optional[threading.Thread] = None
        self._lock = threading.Lock()

    def update_config(self, phone_ip: str, phone_bt_name: str, away_timeout: int):
        with self._lock:
            self.phone_ip = phone_ip
            self.phone_bt_name = phone_bt_name
            self.away_timeout = away_timeout

    def snooze(self, minutes: int):
        """设定免打扰倒计时（用户手动确认在座后，延后指定分钟再次判定）"""
        with self._lock:
            self.snooze_until = time.time() + minutes * 60
            self.is_present = True
            self.last_seen_time = time.time()

    def cancel_snooze(self):
        with self._lock:
            self.snooze_until = 0.0

    def is_snoozing(self) -> bool:
        return time.time() < self.snooze_until

    def get_snooze_remaining_minutes(self) -> int:
        rem = self.snooze_until - time.time()
        return max(0, int(rem / 60))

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
        """极轻量探测 (耗时 <300ms，0% CPU)"""
        if not self.phone_ip or self.phone_ip in ["192.168.31.50", ""]:
            return True

        try:
            cmd = ["ping", "-n", "1", "-w", "500", self.phone_ip]
            res = subprocess.run(
                cmd,
                capture_output=True,
                timeout=1.0,
                creationflags=subprocess.CREATE_NO_WINDOW if hasattr(subprocess, "CREATE_NO_WINDOW") else 0
            )
            if res.returncode == 0:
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
                # 若手机已重新入网，自动提前结束免打扰
                if self.snooze_until > 0:
                    self.snooze_until = 0.0
            else:
                # 检查是否处于用户手动确认的免打扰期内
                if now < self.snooze_until:
                    self.is_present = True
                else:
                    if (now - self.last_seen_time) > self.away_timeout:
                        self.is_present = False

            if old_present != self.is_present and self._callback:
                self._callback(self.is_present)

            for _ in range(self.check_interval):
                if not self._running:
                    break
                threading.Event().wait(1.0)
