import os
import json
import threading

DEFAULT_CONFIG = {
    "presence": {
        "phone_ip": "192.168.31.50",
        "phone_bt_name": "iPhone",
        "check_interval_seconds": 15,
        "away_timeout_seconds": 180,
        "auto_turn_off_light": True
    },
    "lightbar": {
        "ip": "192.168.31.200",
        "token": "your_lightbar_token_here",
        "model": "yeelink.light.lamp15",
        "current_brightness": 85,
        "current_temp": 5000,
        "is_on": True,
        "camera_sync": True,
        "screen_lock_sync": True,
        "presets": {
            "work": {"brightness": 85, "temp": 5000},
            "study": {"brightness": 100, "temp": 4000},
            "entertainment": {"brightness": 30, "temp": 3000},
            "rest": {"brightness": 15, "temp": 2700}
        }
    },
    "server": {
        "host": "192.168.31.100",
        "port": 22,
        "username": "shuxuan",
        "key_path": "",
        "password": "",
        "check_interval_seconds": 10
    },
    "bluetooth": {
        "check_interval_seconds": 30,
        "low_battery_threshold": 20
    },
    "timer": {
        "pomodoro_minutes": 25,
        "sedentary_reminder_minutes": 50,
        "sound_alert": False
    }
}


class ConfigManager:
    def __init__(self, config_path: str):
        self.config_path = config_path
        self._lock = threading.Lock()
        self.data = self._load()

    def _load(self) -> dict:
        if not os.path.exists(self.config_path):
            self._save_raw(DEFAULT_CONFIG)
            return DEFAULT_CONFIG.copy()
        try:
            with open(self.config_path, "r", encoding="utf-8") as f:
                loaded = json.load(f)
            # 浅层合并缺失项
            for k, v in DEFAULT_CONFIG.items():
                if k not in loaded:
                    loaded[k] = v
                elif isinstance(v, dict):
                    for sub_k, sub_v in v.items():
                        if sub_k not in loaded[k]:
                            loaded[k][sub_k] = sub_v
            return loaded
        except Exception as e:
            print(f"[Config] 加载配置文件失败，使用默认配置: {e}")
            return DEFAULT_CONFIG.copy()

    def _save_raw(self, cfg: dict):
        try:
            with open(self.config_path, "w", encoding="utf-8") as f:
                json.dump(cfg, f, indent=2, ensure_ascii=False)
        except Exception as e:
            print(f"[Config] 保存配置文件失败: {e}")

    def save(self):
        with self._lock:
            self._save_raw(self.data)

    def get(self, section: str, key: str = None, default=None):
        with self._lock:
            sec = self.data.get(section, {})
            if key is None:
                return sec
            return sec.get(key, default)

    def set(self, section: str, key: str, value):
        with self._lock:
            if section not in self.data:
                self.data[section] = {}
            self.data[section][key] = value
        self.save()
