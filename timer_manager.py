from PyQt6.QtCore import QObject, QTimer, pyqtSignal

try:
    import win32api
    WIN32_AVAILABLE = True
except ImportError:
    WIN32_AVAILABLE = False


class TimerManager(QObject):
    """
    番茄钟计时器与健康关怀
    基于 Qt 原生 QTimer 驱动，1秒精准触发，杜绝线程调度延迟与卡顿
    """
    pomo_tick = pyqtSignal(int, str, bool)     # remaining_sec, "24:59", is_running
    pomo_finished = pyqtSignal()
    health_tick = pyqtSignal(int, int)         # active_mins, target_mins
    sedentary_alert = pyqtSignal()

    def __init__(self, pomodoro_minutes: int = 25, sedentary_minutes: int = 50, parent=None):
        super().__init__(parent)
        self.pomo_target_seconds = pomodoro_minutes * 60
        self.pomo_remaining_seconds = self.pomo_target_seconds
        self.pomo_is_running = False

        self.sedentary_target_minutes = sedentary_minutes
        self.active_minutes = 0
        self.is_present = True

        self._second_counter = 0

        # 主定时器 (每 1000ms 精准触发)
        self._timer = QTimer(self)
        self._timer.setInterval(1000)
        self._timer.timeout.connect(self._on_second_tick)

    def start(self):
        if not self._timer.isActive():
            self._timer.start()

    def stop(self):
        if self._timer.isActive():
            self._timer.stop()

    def update_config(self, pomo_mins: int, sed_mins: int):
        self.pomo_target_seconds = pomo_mins * 60
        if not self.pomo_is_running:
            self.pomo_remaining_seconds = self.pomo_target_seconds
        self.sedentary_target_minutes = sed_mins
        self.pomo_tick.emit(self.pomo_remaining_seconds, self.get_pomo_string(), self.pomo_is_running)
        self.health_tick.emit(self.active_minutes, self.sedentary_target_minutes)

    def toggle_pomodoro(self) -> bool:
        self.pomo_is_running = not self.pomo_is_running
        self.pomo_tick.emit(self.pomo_remaining_seconds, self.get_pomo_string(), self.pomo_is_running)
        return self.pomo_is_running

    def reset_pomodoro(self):
        self.pomo_is_running = False
        self.pomo_remaining_seconds = self.pomo_target_seconds
        self.pomo_tick.emit(self.pomo_remaining_seconds, self.get_pomo_string(), self.pomo_is_running)

    def drink_water(self):
        self.active_minutes = 0
        self.health_tick.emit(self.active_minutes, self.sedentary_target_minutes)

    def set_presence(self, present: bool):
        self.is_present = present

    def get_pomo_string(self) -> str:
        m = self.pomo_remaining_seconds // 60
        s = self.pomo_remaining_seconds % 60
        return f"{m:02d}:{s:02d}"

    def _get_idle_seconds(self) -> float:
        if not WIN32_AVAILABLE:
            return 0.0
        try:
            last_input = win32api.GetLastInputInfo()
            tick_count = win32api.GetTickCount()
            return (tick_count - last_input) / 1000.0
        except Exception:
            return 0.0

    def _on_second_tick(self):
        self._second_counter += 1

        # 1. 番茄钟实时倒计时
        if self.pomo_is_running:
            if self.pomo_remaining_seconds > 0:
                self.pomo_remaining_seconds -= 1
                self.pomo_tick.emit(self.pomo_remaining_seconds, self.get_pomo_string(), True)
            else:
                self.pomo_is_running = False
                self.pomo_remaining_seconds = self.pomo_target_seconds
                self.pomo_tick.emit(self.pomo_remaining_seconds, self.get_pomo_string(), False)
                self.pomo_finished.emit()

        # 2. 久坐累计处理 (每 60 秒检查一次真实在位键鼠活动)
        if self._second_counter % 60 == 0:
            idle = self._get_idle_seconds()
            if self.is_present and idle < 300:
                self.active_minutes += 1
                if self.active_minutes >= self.sedentary_target_minutes:
                    self.sedentary_alert.emit()
            self.health_tick.emit(self.active_minutes, self.sedentary_target_minutes)
