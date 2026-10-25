import time
import threading
from typing import Optional, Callable

try:
    from miio.device import Device
    from miio.exceptions import DeviceException
    MIIO_AVAILABLE = True
except ImportError:
    MIIO_AVAILABLE = False


class Mijia1SLight:
    """
    米家屏幕挂灯 1S (yeelink.light.lamp15) 局域网控制类
    基于 MIoT 规范:
      - siid 2, piid 1: 开关 (bool)
      - siid 2, piid 2: 亮度 (int: 1 - 100)
      - siid 2, piid 3: 色温 (int: 2700 - 6500)
    """

    SIID_LIGHT = 2
    PIID_POWER = 1
    PIID_BRIGHTNESS = 2
    PIID_COLOR_TEMP = 3

    def __init__(self, ip: str, token: str, initial_on: bool = True, initial_bri: int = 85, initial_temp: int = 5000):
        self.ip = ip
        self.token = token
        self._device: Optional[Device] = None
        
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
        if not MIIO_AVAILABLE:
            print("[Light] 提示: 未安装 python-miio 库，当前使用本地模拟控制模式。")
            self.is_connected = False
            return

        if not self.ip or not self.token or len(self.token) != 32 or self.token == "your_lightbar_token_here":
            print(f"[Light] 提示: 尚未配置有效 IP 与 32位 Token (当前 IP: {self.ip})，挂灯处于就绪/本地状态。")
            self.is_connected = False
            return

        try:
            self._device = Device(self.ip, self.token)
            self.is_connected = True
            print(f"[Light] 成功连接至挂灯: {self.ip}")
            threading.Thread(target=self.refresh_state, daemon=True).start()
        except Exception as e:
            print(f"[Light] 初始化连接异常: {e}")
            self.is_connected = False

    def update_credentials(self, ip: str, token: str):
        self.ip = ip
        self.token = token
        self._init_device()

    def set_state_change_callback(self, cb: Callable):
        self._on_state_changed = cb

    def _start_worker(self):
        self._worker_thread = threading.Thread(target=self._worker_loop, daemon=True)
        self._worker_thread.start()

    def _worker_loop(self):
        """后台合并发送队列，避免高频拖动滑块时堵塞网络与挂灯"""
        while self._running:
            time.sleep(0.08)
            with self._lock:
                if not self._pending_updates:
                    continue
                updates = self._pending_updates.copy()
                self._pending_updates.clear()

            if not self._device or not self.is_connected:
                continue

            commands = []
            if "power" in updates:
                commands.append({"did": "light", "siid": self.SIID_LIGHT, "piid": self.PIID_POWER, "value": updates["power"]})
            if "brightness" in updates:
                commands.append({"did": "light", "siid": self.SIID_LIGHT, "piid": self.PIID_BRIGHTNESS, "value": int(updates["brightness"])})
            if "color_temp" in updates:
                commands.append({"did": "light", "siid": self.SIID_LIGHT, "piid": self.PIID_COLOR_TEMP, "value": int(updates["color_temp"])})

            if commands:
                try:
                    self._device.send("set_properties", commands)
                except Exception as e:
                    print(f"[Light] 发送指令错误: {e}")
                    self.is_connected = False

    def refresh_state(self):
        if not self._device or not self.is_connected:
            return
        try:
            params = [
                {"did": "light", "siid": self.SIID_LIGHT, "piid": self.PIID_POWER},
                {"did": "light", "siid": self.SIID_LIGHT, "piid": self.PIID_BRIGHTNESS},
                {"did": "light", "siid": self.SIID_LIGHT, "piid": self.PIID_COLOR_TEMP},
            ]
            res = self._device.send("get_properties", params)
            if res and isinstance(res, list) and len(res) >= 3:
                self.power = bool(res[0].get("value", self.power))
                self.brightness = int(res[1].get("value", self.brightness))
                self.color_temp = int(res[2].get("value", self.color_temp))
                if self._on_state_changed:
                    self._on_state_changed(self.power, self.brightness, self.color_temp)
        except Exception as e:
            print(f"[Light] 状态拉取失败: {e}")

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
