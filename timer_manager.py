from PyQt6.QtCore import QObject, QTimer, pyqtSignal

try:
    import win32api
    WIN32_AVAILABLE = True
except ImportError:
    WIN32_AVAILABLE = False


class TimerManager(QObject):
    """
    番茄钟计时器与健康关怀
    支持状态切换（idle / running / paused）、实时时长调整与重置
    """
    pomo_tick = pyqtSignal(int, str, str)      # remaining_sec, "24:59", state ("idle"|"running"|"paused")
    pomo_finished = pyqtSignal()
    health_tick = pyqtSignal(int, int)         # active_mins, target_mins
    sedentary_alert = pyqtSignal()

    MIN_POMO_MINUTES = 1
    MAX_POMO_MINUTES = 180
    MIN_SED_MINUTES = 10
    MAX_SED_MINUTES = 240

    def __init__(self, pomodoro_minutes: int = 25, sedentary_minutes: int = 50, parent=None):
        super().__init__(parent)
        pomo_mins = max(self.MIN_POMO_MINUTES, min(self.MAX_POMO_MINUTES, int(pomodoro_minutes)))
        sed_mins = max(self.MIN_SED_MINUTES, min(self.MAX_SED_MINUTES, int(sedentary_minutes)))

        self.pomo_target_seconds = pomo_mins * 60
        self.pomo_remaining_seconds = self.pomo_target_seconds
        self.pomo_state = "idle"  # "idle" | "running" | "paused"

        self.sedentary_target_minutes = sed_mins
        self.active_minutes = 0
        self._second_counter = 0

        # 主定时器 (每 1000ms 精准触发)
        self._timer = QTimer(self)
        self._timer.setInterval(1000)
        self._timer.timeout.connect(self._on_second_tick)

    @property
    def pomo_target_minutes(self) -> int:
        return max(1, self.pomo_target_seconds // 60)

    def start(self):
        if not self._timer.isActive():
            self._timer.start()

    def stop(self):
        if self._timer.isActive():
            self._timer.stop()

    def _emit_pomo(self):
        self.pomo_tick.emit(self.pomo_remaining_seconds, self.get_pomo_string(), self.pomo_state)

    def update_config(self, pomo_mins: int, sed_mins: int):
        pomo_mins = max(self.MIN_POMO_MINUTES, min(self.MAX_POMO_MINUTES, int(pomo_mins)))
        sed_mins = max(self.MIN_SED_MINUTES, min(self.MAX_SED_MINUTES, int(sed_mins)))

        self.pomo_target_seconds = pomo_mins * 60
        if self.pomo_state == "idle":
            self.pomo_remaining_seconds = self.pomo_target_seconds

        self.sedentary_target_minutes = sed_mins
        self._emit_pomo()
        self.health_tick.emit(self.active_minutes, self.sedentary_target_minutes)

    def set_pomodoro_minutes(self, minutes: int) -> int:
        mins = max(self.MIN_POMO_MINUTES, min(self.MAX_POMO_MINUTES, int(minutes)))
        old_target = self.pomo_target_seconds
        self.pomo_target_seconds = mins * 60
        if self.pomo_state == "idle":
            self.pomo_remaining_seconds = self.pomo_target_seconds
        else:
            delta_sec = self.pomo_target_seconds - old_target
            self.pomo_remaining_seconds = max(
                60, min(self.MAX_POMO_MINUTES * 60, self.pomo_remaining_seconds + delta_sec)
            )
        self._emit_pomo()
        return mins

    def adjust_pomodoro_minutes(self, delta: int) -> int:
        cur = self.pomo_target_minutes
        return self.set_pomodoro_minutes(cur + delta)

    def toggle_pomodoro(self) -> str:
        if self.pomo_state == "running":
            self.pomo_state = "paused"
        else:
            if self.pomo_remaining_seconds <= 0:
                self.pomo_remaining_seconds = self.pomo_target_seconds
            self.pomo_state = "running"
        self._emit_pomo()
        return self.pomo_state

    def reset_pomodoro(self):
        self.pomo_state = "idle"
        self.pomo_remaining_seconds = self.pomo_target_seconds
        self._emit_pomo()

    def drink_water(self):
        self.active_minutes = 0
        self.health_tick.emit(self.active_minutes, self.sedentary_target_minutes)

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
        if self.pomo_state == "running":
            if self.pomo_remaining_seconds > 0:
                self.pomo_remaining_seconds -= 1
                self._emit_pomo()
            else:
                self.pomo_state = "idle"
                self.pomo_remaining_seconds = self.pomo_target_seconds
                self._emit_pomo()
                self.pomo_finished.emit()

        # 2. 久坐累计处理 (每 60 秒检查一次真实键鼠活动)
        if self._second_counter % 60 == 0:
            idle = self._get_idle_seconds()
            if idle < 300:
                self.active_minutes += 1
                if self.active_minutes >= self.sedentary_target_minutes:
                    self.sedentary_alert.emit()
            self.health_tick.emit(self.active_minutes, self.sedentary_target_minutes)
