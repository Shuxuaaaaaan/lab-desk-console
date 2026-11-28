import os
import json
import threading

DEFAULT_CONFIG = {
    "lightbar": {
        "ip": "192.168.1.237",
        "token": "09b3e686cec1bdb29dd6baa842ded2a0",
        "did": "976172954",
        "model": "yeelink.light.lamp22",
        "current_brightness": 85,
        "current_temp": 5000,
        "is_on": True,
        "presets": {
            "work": {"brightness": 85, "temp": 5000},
            "study": {"brightness": 100, "temp": 4000},
            "entertainment": {"brightness": 30, "temp": 3000},
            "rest": {"brightness": 15, "temp": 2700}
        }
    },
    "lcd": {
        "port": "AUTO",
        "power": True,
        "auto_brightness": True,
        "brightness": 80,
        "modes": ["clock"],
        "mode_rules": {}
    },
    "automation": {
        "screen_lock_sync": True,
        "fullscreen_game_sync": True,
        "camera_sync": True,
        "fullscreen_dim_brightness": 25,
        "camera_fill_brightness": 100
    },
    "timer": {
        "pomodoro_focus_minutes": 30,
        "pomodoro_break_minutes": 10,
        "sedentary_reminder_minutes": 50
    }
}


class ConfigManager:
    """
    配置管理器 (内存高效读写 + 防抖延迟落盘)
    杜绝高频滑块拖动时反复触发磁盘 IO 导致界面卡顿
    """
    def __init__(self, config_path: str):
        self.config_path = config_path
        self._lock = threading.Lock()
        self.data = self._load()
        self._save_timer = None

    def _load(self) -> dict:
        if not os.path.exists(self.config_path):
            self._save_raw(DEFAULT_CONFIG)
            return DEFAULT_CONFIG.copy()
        try:
            with open(self.config_path, "r", encoding="utf-8") as f:
                loaded = json.load(f)
            if isinstance(loaded.get("lcd"), dict) and "modes" not in loaded["lcd"] and "mode" in loaded["lcd"]:
                legacy_mode = str(loaded["lcd"].pop("mode") or "clock").lower()
                if legacy_mode in ("clock", "stats", "pomo", "pet", "audio", "ai"):
                    loaded["lcd"]["modes"] = [legacy_mode]
            for k, v in DEFAULT_CONFIG.items():
                if k not in loaded:
                    loaded[k] = v
                elif isinstance(v, dict):
                    for sub_k, sub_v in v.items():
                        if sub_k not in loaded[k]:
                            loaded[k][sub_k] = sub_v
            return loaded
        except Exception as e:
            return DEFAULT_CONFIG.copy()

    def _save_raw(self, cfg: dict):
        try:
            with open(self.config_path, "w", encoding="utf-8") as f:
                json.dump(cfg, f, indent=2, ensure_ascii=False)
        except Exception as e:
            pass

    def save(self):
        """立即同步保存至磁盘"""
        with self._lock:
            self._save_raw(self.data)

    def save_delayed(self, delay: float = 1.0):
        """防抖异步保存，避免滑块每滑动 1 像素写一次磁盘"""
        if self._save_timer is not None:
            self._save_timer.cancel()
        self._save_timer = threading.Timer(delay, self.save)
        self._save_timer.daemon = True
        self._save_timer.start()

    def get(self, section: str, key: str = None, default=None):
        with self._lock:
            sec = self.data.get(section, {})
            if key is None:
                return sec
            return sec.get(key, default)

    def set(self, section: str, key: str, value, immediate_save: bool = False):
        with self._lock:
            if section not in self.data:
                self.data[section] = {}
            self.data[section][key] = value
        
        if immediate_save:
            self.save()
        else:
            self.save_delayed(1.0)
