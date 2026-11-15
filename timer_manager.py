from PyQt6.QtCore import QObject, QTimer, pyqtSignal

try:
    import win32api
    WIN32_AVAILABLE = True
except ImportError:
    WIN32_AVAILABLE = False


class TimerManager(QObject):
    """
    循环番茄钟计时器与久坐健康关怀
    - 支持 学习(focus) <-> 休息(break) 自动循环切换
    - 支持学习时长、休息时长、久坐提醒时长实时调整，以及暂停/继续与重置
    """
    pomo_tick = pyqtSignal(int, str, str, str, int)  # remaining_sec, "30:00", state, phase, target_sec
    pomo_phase_finished = pyqtSignal(str)            # finished phase ("focus" | "break")
    health_tick = pyqtSignal(int, int)               # active_mins, target_mins
    sedentary_alert = pyqtSignal()

    MIN_FOCUS_MINUTES = 1
    MAX_FOCUS_MINUTES = 180
    MIN_BREAK_MINUTES = 1
    MAX_BREAK_MINUTES = 60
    MIN_SED_MINUTES = 10
    MAX_SED_MINUTES = 240

    def __init__(
        self,
        focus_minutes: int = 30,
        break_minutes: int = 10,
        sedentary_minutes: int = 50,
        parent=None,
    ):
        super().__init__(parent)
        self.focus_target_minutes = max(self.MIN_FOCUS_MINUTES, min(self.MAX_FOCUS_MINUTES, int(focus_minutes)))
        self.break_target_minutes = max(self.MIN_BREAK_MINUTES, min(self.MAX_BREAK_MINUTES, int(break_minutes)))
        self.sedentary_target_minutes = max(self.MIN_SED_MINUTES, min(self.MAX_SED_MINUTES, int(sedentary_minutes)))

        self.pomo_phase = "focus"   # "focus" | "break"
        self.pomo_state = "idle"    # "idle" | "running" | "paused"
        self.pomo_remaining_seconds = self.focus_target_minutes * 60

        self.active_minutes = 0
        self._second_counter = 0

        self._timer = QTimer(self)
        self._timer.setInterval(1000)
        self._timer.timeout.connect(self._on_second_tick)

    @property
    def current_phase_target_seconds(self) -> int:
        if self.pomo_phase == "break":
            return self.break_target_minutes * 60
        return self.focus_target_minutes * 60

    def start(self):
        if not self._timer.isActive():
            self._timer.start()

    def stop(self):
        if self._timer.isActive():
            self._timer.stop()

    def _emit_pomo(self):
        self.pomo_tick.emit(
            self.pomo_remaining_seconds,
            self.get_pomo_string(),
            self.pomo_state,
            self.pomo_phase,
            self.current_phase_target_seconds,
        )

    def update_config(self, focus_mins: int, break_mins: int, sed_mins: int):
        self.focus_target_minutes = max(self.MIN_FOCUS_MINUTES, min(self.MAX_FOCUS_MINUTES, int(focus_mins)))
        self.break_target_minutes = max(self.MIN_BREAK_MINUTES, min(self.MAX_BREAK_MINUTES, int(break_mins)))
        self.sedentary_target_minutes = max(self.MIN_SED_MINUTES, min(self.MAX_SED_MINUTES, int(sed_mins)))

        if self.pomo_state == "idle":
            self.pomo_remaining_seconds = self.current_phase_target_seconds

        self._emit_pomo()
        self.health_tick.emit(self.active_minutes, self.sedentary_target_minutes)

    def set_focus_minutes(self, mins: int) -> int:
        return self.adjust_focus_minutes(int(mins) - self.focus_target_minutes)

    def adjust_focus_minutes(self, delta: int) -> int:
        old_target_sec = self.focus_target_minutes * 60
        new_mins = max(self.MIN_FOCUS_MINUTES, min(self.MAX_FOCUS_MINUTES, self.focus_target_minutes + int(delta)))
        self.focus_target_minutes = new_mins
        if self.pomo_phase == "focus":
            if self.pomo_state == "idle":
                self.pomo_remaining_seconds = new_mins * 60
            else:
                diff = new_mins * 60 - old_target_sec
                self.pomo_remaining_seconds = max(60, min(self.MAX_FOCUS_MINUTES * 60, self.pomo_remaining_seconds + diff))
        self._emit_pomo()
        return new_mins

    def set_break_minutes(self, mins: int) -> int:
        return self.adjust_break_minutes(int(mins) - self.break_target_minutes)

    def adjust_break_minutes(self, delta: int) -> int:
        old_target_sec = self.break_target_minutes * 60
        new_mins = max(self.MIN_BREAK_MINUTES, min(self.MAX_BREAK_MINUTES, self.break_target_minutes + int(delta)))
        self.break_target_minutes = new_mins
        if self.pomo_phase == "break":
            if self.pomo_state == "idle":
                self.pomo_remaining_seconds = new_mins * 60
            else:
                diff = new_mins * 60 - old_target_sec
                self.pomo_remaining_seconds = max(60, min(self.MAX_BREAK_MINUTES * 60, self.pomo_remaining_seconds + diff))
        self._emit_pomo()
        return new_mins

    def set_sedentary_minutes(self, mins: int) -> int:
        return self.adjust_sedentary_minutes(int(mins) - self.sedentary_target_minutes)

    def adjust_sedentary_minutes(self, delta: int) -> int:
        new_mins = max(self.MIN_SED_MINUTES, min(self.MAX_SED_MINUTES, self.sedentary_target_minutes + int(delta)))
        self.sedentary_target_minutes = new_mins
        self.health_tick.emit(self.active_minutes, self.sedentary_target_minutes)
        return new_mins

    def toggle_pomodoro(self) -> str:
        if self.pomo_state == "running":
            self.pomo_state = "paused"
        else:
            if self.pomo_remaining_seconds <= 0:
                self.pomo_remaining_seconds = self.current_phase_target_seconds
            self.pomo_state = "running"
        self._emit_pomo()
        return self.pomo_state

    def reset_pomodoro(self):
        self.pomo_state = "idle"
        self.pomo_phase = "focus"
        self.pomo_remaining_seconds = self.focus_target_minutes * 60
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

        # 1. 循环番茄钟倒计时 (学习 <-> 休息)
        if self.pomo_state == "running":
            if self.pomo_remaining_seconds > 0:
                self.pomo_remaining_seconds -= 1
                self._emit_pomo()
            else:
                finished_phase = self.pomo_phase
                if finished_phase == "focus":
                    self.pomo_phase = "break"
                    self.pomo_remaining_seconds = self.break_target_minutes * 60
                else:
                    self.pomo_phase = "focus"
                    self.pomo_remaining_seconds = self.focus_target_minutes * 60
                self._emit_pomo()
                self.pomo_phase_finished.emit(finished_phase)

        # 2. 久坐累计处理 (每 60 秒检查一次真实键鼠活动)
        if self._second_counter % 60 == 0:
            idle = self._get_idle_seconds()
            if idle < 300:
                self.active_minutes += 1
                if self.active_minutes >= self.sedentary_target_minutes:
                    self.sedentary_alert.emit()
            self.health_tick.emit(self.active_minutes, self.sedentary_target_minutes)
