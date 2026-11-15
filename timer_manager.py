from PyQt6.QtCore import QObject, QTimer, pyqtSignal

try:
    import win32api
    WIN32_AVAILABLE = True
except ImportError:
    WIN32_AVAILABLE = False


class TimerManager(QObject):
    """
    同级双计时器模块：循环番茄钟（学习 <-> 休息） + 久坐提醒（活跃倒计时）
    两者均支持时长实时调整、暂停/继续与重置。
    """
    pomo_tick = pyqtSignal(int, str, str, str, int)  # remaining_sec, "30:00", state, phase, target_sec
    pomo_phase_finished = pyqtSignal(str)            # finished phase ("focus" | "break")
    health_tick = pyqtSignal(int, str, str, int)     # remaining_sec, "50:00", status ("running"|"paused"|"away"|"alert"), target_mins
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

        # 1. 循环番茄钟状态
        self.pomo_phase = "focus"   # "focus" | "break"
        self.pomo_state = "idle"    # "idle" | "running" | "paused"
        self.pomo_remaining_seconds = self.focus_target_minutes * 60

        # 2. 久坐提醒状态 (倒计时，键鼠活跃且未暂停时递减)
        self.sed_state = "running"  # "running" | "paused"
        self.sed_remaining_seconds = self.sedentary_target_minutes * 60
        self._sed_is_away = False
        self._sed_overdue_seconds = 0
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

    @staticmethod
    def _format_mmss(total_seconds: int) -> str:
        s_total = max(0, int(total_seconds))
        return f"{s_total // 60:02d}:{s_total % 60:02d}"

    def get_pomo_string(self) -> str:
        return self._format_mmss(self.pomo_remaining_seconds)

    def get_sed_string(self) -> str:
        return self._format_mmss(self.sed_remaining_seconds)

    def get_sed_display_status(self) -> str:
        if self.sed_state == "paused":
            return "paused"
        if self.sed_remaining_seconds <= 0:
            return "alert"
        if self._sed_is_away:
            return "away"
        return "running"

    def _emit_pomo(self):
        self.pomo_tick.emit(
            self.pomo_remaining_seconds,
            self.get_pomo_string(),
            self.pomo_state,
            self.pomo_phase,
            self.current_phase_target_seconds,
        )

    def _emit_health(self):
        self.health_tick.emit(
            self.sed_remaining_seconds,
            self.get_sed_string(),
            self.get_sed_display_status(),
            self.sedentary_target_minutes,
        )

    def update_config(self, focus_mins: int, break_mins: int, sed_mins: int):
        old_sed_sec = self.sedentary_target_minutes * 60
        self.focus_target_minutes = max(self.MIN_FOCUS_MINUTES, min(self.MAX_FOCUS_MINUTES, int(focus_mins)))
        self.break_target_minutes = max(self.MIN_BREAK_MINUTES, min(self.MAX_BREAK_MINUTES, int(break_mins)))
        self.sedentary_target_minutes = max(self.MIN_SED_MINUTES, min(self.MAX_SED_MINUTES, int(sed_mins)))

        if self.pomo_state == "idle":
            self.pomo_remaining_seconds = self.current_phase_target_seconds

        new_sed_sec = self.sedentary_target_minutes * 60
        if new_sed_sec != old_sed_sec:
            if self.sed_remaining_seconds <= 0:
                self.sed_remaining_seconds = new_sed_sec
            else:
                self.sed_remaining_seconds = max(
                    60, min(self.MAX_SED_MINUTES * 60, self.sed_remaining_seconds + (new_sed_sec - old_sed_sec))
                )

        self._emit_pomo()
        self._emit_health()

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
        old_sec = self.sedentary_target_minutes * 60
        new_mins = max(self.MIN_SED_MINUTES, min(self.MAX_SED_MINUTES, self.sedentary_target_minutes + int(delta)))
        self.sedentary_target_minutes = new_mins
        diff = new_mins * 60 - old_sec
        if self.sed_remaining_seconds <= 0:
            self.sed_remaining_seconds = new_mins * 60
        else:
            self.sed_remaining_seconds = max(60, min(self.MAX_SED_MINUTES * 60, self.sed_remaining_seconds + diff))
        self._emit_health()
        return new_mins

    # -------- 番茄钟控制 --------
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

    # -------- 久坐提醒控制 --------
    def toggle_sedentary(self) -> str:
        if self.sed_state == "running":
            self.sed_state = "paused"
        else:
            self.sed_state = "running"
        self._emit_health()
        return self.sed_state

    def reset_sedentary(self):
        self.sed_remaining_seconds = self.sedentary_target_minutes * 60
        self._sed_overdue_seconds = 0
        self._sed_is_away = False
        self.sed_state = "running"
        self._emit_health()

    def drink_water(self):
        self.reset_sedentary()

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

        # 2. 久坐提醒实时倒计时 (仅在键鼠活跃且未手动暂停时递减)
        if self.sed_state == "running":
            # 每 5 秒抽样一次 Win32 GetLastInputInfo，几乎零 CPU 开销
            if self._second_counter % 5 == 1:
                self._sed_is_away = self._get_idle_seconds() >= 300

            if not self._sed_is_away:
                if self.sed_remaining_seconds > 0:
                    self.sed_remaining_seconds -= 1
                    self._emit_health()
                    if self.sed_remaining_seconds == 0:
                        self._sed_overdue_seconds = 0
                        self.sedentary_alert.emit()
                else:
                    self._sed_overdue_seconds += 1
                    # 超时后若未重置，每 10 分钟温和提醒一次
                    if self._sed_overdue_seconds % 600 == 0:
                        self.sedentary_alert.emit()
            elif self._second_counter % 5 == 1:
                self._emit_health()
