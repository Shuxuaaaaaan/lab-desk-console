import time
import threading
from typing import Optional, Callable
from lan_client import MijiaLanClient


class Mijia1SLight:
    """
    米家屏幕挂灯 1S / Pro (yeelink.light.lamp22 / lamp15) 本地局域网直连控制类
    基于 MiIO UDP 54321 协议，纯 Python + AES 本地加密通信，延迟 <5ms
    MIoT Spec:
      - siid 2, piid 1: 开关 (bool)
      - siid 2, piid 2: 亮度 (int: 1 - 100)
      - siid 2, piid 3: 色温 (int: 2700 - 6500)
    """

    SIID_LIGHT = 2
    PIID_POWER = 1
    PIID_BRIGHTNESS = 2
    PIID_COLOR_TEMP = 3

    def __init__(self, ip: str = "", token: str = "", did: str = "", initial_on: bool = True, initial_bri: int = 85, initial_temp: int = 5000):
        self.ip = ip
        self.token = token
        self.did = did

        self.lan_client = MijiaLanClient(ip=self.ip, token=self.token, did=self.did)
        
        self.is_connected = False
        self.power = initial_on
        self.brightness = initial_bri
        self.color_temp = initial_temp
        
        self._lock = threading.Lock()
        self._pending_updates = {}
        self._worker_thread = None
        self._running = True
        self._on_state_changed: Optional[Callable] = None

        self._init_device()
        self._start_worker()

    def _init_device(self):
        if not self.lan_client.is_configured:
            self.is_connected = False
            return

        self.is_connected = True
        # 异步拉取一次真实当前硬件状态
        threading.Thread(target=self.refresh_state, daemon=True).start()

    def update_credentials(self, ip: str, token: str, did: str = ""):
        self.ip = ip
        self.token = token
        if did:
            self.did = did
        self.lan_client.update_config(ip=self.ip, token=self.token, did=self.did)
        self._init_device()

    def set_state_change_callback(self, cb: Callable):
        self._on_state_changed = cb

    def _start_worker(self):
        self._worker_thread = threading.Thread(target=self._worker_loop, daemon=True)
        self._worker_thread.start()

    def _worker_loop(self):
        """后台合并发送队列，避免高频拖动滑块时堵塞网络与挂灯"""
        while self._running:
            time.sleep(0.06)
            with self._lock:
                if not self._pending_updates:
                    continue
                updates = self._pending_updates.copy()
                self._pending_updates.clear()

            if not self.lan_client.is_configured:
                continue

            commands = []
            did_val = self.did or self.lan_client.did or "light"
            if "power" in updates:
                commands.append({"did": did_val, "siid": self.SIID_LIGHT, "piid": self.PIID_POWER, "value": updates["power"]})
            if "brightness" in updates:
                commands.append({"did": did_val, "siid": self.SIID_LIGHT, "piid": self.PIID_BRIGHTNESS, "value": int(updates["brightness"])})
            if "color_temp" in updates:
                commands.append({"did": did_val, "siid": self.SIID_LIGHT, "piid": self.PIID_COLOR_TEMP, "value": int(updates["color_temp"])})

            if commands:
                try:
                    ok = self.lan_client.set_properties(commands)
                    if ok:
                        self.is_connected = True
                except Exception as e:
                    self.is_connected = False

    def refresh_state(self):
        if not self.lan_client.is_configured:
            return
        try:
            did_val = self.did or self.lan_client.did or "light"
            params = [
                {"did": did_val, "siid": self.SIID_LIGHT, "piid": self.PIID_POWER},
                {"did": did_val, "siid": self.SIID_LIGHT, "piid": self.PIID_BRIGHTNESS},
                {"did": did_val, "siid": self.SIID_LIGHT, "piid": self.PIID_COLOR_TEMP},
            ]
            res = self.lan_client.get_properties(params)
            if res and isinstance(res, list) and len(res) >= 3:
                self.power = bool(res[0].get("value", self.power))
                self.brightness = int(res[1].get("value", self.brightness))
                self.color_temp = int(res[2].get("value", self.color_temp))
                self.is_connected = True
                if self._on_state_changed:
                    self._on_state_changed(self.power, self.brightness, self.color_temp)
        except Exception as e:
            pass

    def set_power(self, on: bool):
        self.power = on
        with self._lock:
            self._pending_updates["power"] = on
        if self._on_state_changed:
            self._on_state_changed(self.power, self.brightness, self.color_temp)

    def set_brightness(self, bri: int):
        bri = max(1, min(100, int(bri)))
        self.brightness = bri
        with self._lock:
            self._pending_updates["brightness"] = bri
        if self._on_state_changed:
            self._on_state_changed(self.power, self.brightness, self.color_temp)

    def set_color_temp(self, temp: int):
        # 100K 步进量化
        temp = round(temp / 100) * 100
        temp = max(2700, min(6500, int(temp)))
        self.color_temp = temp
        with self._lock:
            self._pending_updates["color_temp"] = temp
        if self._on_state_changed:
            self._on_state_changed(self.power, self.brightness, self.color_temp)

    def set_scene(self, bri: int, temp: int):
        if not self.power:
            self.set_power(True)
        self.set_brightness(bri)
        self.set_color_temp(temp)

    def toggle(self):
        self.set_power(not self.power)

    def close(self):
        self._running = False
