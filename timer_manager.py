import time
import threading
from typing import Callable, Optional

try:
    import win32api
    WIN32_AVAILABLE = True
except ImportError:
    WIN32_AVAILABLE = False


class TimerManager:
    """
    番茄钟计时器与久坐/喝水健康助理
    基于物理输入真实检测（Win32 GetLastInputInfo）避免静止时误计
    """

    def __init__(self, pomodoro_minutes: int = 25, sedentary_minutes: int = 50):
        self.pomo_target_seconds = pomodoro_minutes * 60
        self.pomo_remaining_seconds = self.pomo_target_seconds
        self.pomo_is_running = False

        self.sedentary_target_minutes = sedentary_minutes
        self.active_minutes = 0
        self.is_present = True

        self._on_pomo_tick: Optional[Callable[[int, str], None]] = None
        self._on_pomo_finish: Optional[Callable[[], None]] = None
        self._on_health_tick: Optional[Callable[[int, int], None]] = None
        self._on_sedentary_alert: Optional[Callable[[], None]] = None

        self._running = False
        self._thread: Optional[threading.Thread] = None
        self._lock = threading.Lock()

    def set_callbacks(self, on_pomo_tick=None, on_pomo_finish=None, on_health_tick=None, on_sedentary_alert=None):
        self._on_pomo_tick = on_pomo_tick
        self._on_pomo_finish = on_pomo_finish
        self._on_health_tick = on_health_tick
        self._on_sedentary_alert = on_sedentary_alert

    def update_config(self, pomo_mins: int, sed_mins: int):
        with self._lock:
            self.pomo_target_seconds = pomo_mins * 60
            if not self.pomo_is_running:
                self.pomo_remaining_seconds = self.pomo_target_seconds
            self.sedentary_target_minutes = sed_mins

    def start(self):
        if self._running:
            return
        self._running = True
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def stop(self):
        self._running = False

    # --------- 番茄钟控制 ---------
    def toggle_pomodoro(self) -> bool:
        with self._lock:
            self.pomo_is_running = not self.pomo_is_running
            return self.pomo_is_running

    def reset_pomodoro(self):
        with self._lock:
            self.pomo_is_running = False
            self.pomo_remaining_seconds = self.pomo_target_seconds
        if self._on_pomo_tick:
            self._on_pomo_tick(self.pomo_remaining_seconds, self.get_pomo_string())

    def get_pomo_string(self) -> str:
        m = self.pomo_remaining_seconds // 60
        s = self.pomo_remaining_seconds % 60
        return f"{m:02d}:{s:02d}"

    # --------- 健康管理 ---------
    def drink_water(self):
        """记录喝水，重置久坐时长"""
        with self._lock:
            self.active_minutes = 0
        if self._on_health_tick:
            self._on_health_tick(self.active_minutes, self.sedentary_target_minutes)

    def set_presence(self, present: bool):
        self.is_present = present

    def _get_idle_seconds(self) -> float:
        if not WIN32_AVAILABLE:
            return 0.0
        try:
            last_input = win32api.GetLastInputInfo()
            tick_count = win32api.GetTickCount()
            return (tick_count - last_input) / 1000.0
        except Exception:
            return 0.0

    def _loop(self):
        second_counter = 0
        while self._running:
            time.sleep(1.0)
            second_counter += 1

            # 1. 番茄钟倒计时处理
            if self.pomo_is_running:
                with self._lock:
                    if self.pomo_remaining_seconds > 0:
                        self.pomo_remaining_seconds -= 1
                    else:
                        self.pomo_is_running = False
                        if self._on_pomo_finish:
                            self._on_pomo_finish()
                
                if self._on_pomo_tick:
                    self._on_pomo_tick(self.pomo_remaining_seconds, self.get_pomo_string())

            # 2. 久坐累计处理 (每 60 秒检查一次真实在位活动)
            if second_counter % 60 == 0:
                idle = self._get_idle_seconds()
                # 只有在“手机在工位 + 用户在过去 5 分钟内有敲击键鼠”时才算专注工作时间
                if self.is_present and idle < 300:
                    with self._lock:
                        self.active_minutes += 1
                        if self.active_minutes >= self.sedentary_target_minutes:
                            if self._on_sedentary_alert:
                                self._on_sedentary_alert()
                
                if self._on_health_tick:
                    self._on_health_tick(self.active_minutes, self.sedentary_target_minutes)
