import ctypes
import math
import queue
import struct
import threading
import time
import zlib
from typing import Callable, Optional

from PyQt6.QtCore import QObject, pyqtSignal

from lcd_extras import EXTRA_MODE_KEYS
from lcd_ui import LCDUiEngine
from telemetry_providers import (
    AIQuotaProvider,
    AudioSpectrumProvider,
    HardwareTelemetryProvider,
    MarketDataProvider,
    WeatherProvider,
)

try:
    import serial
    import serial.tools.list_ports
    SERIAL_AVAILABLE = True
except ImportError:
    SERIAL_AVAILABLE = False


LCD_WIDTH = 128
LCD_HEIGHT = 64
STM32_VID = 0x0483
STM32_PID = 0x5740
LCD_BAUDRATE = 921600

PRIMARY_MODES = ("clock", "stats", "pomo", "pet", "audio", "ai", "weather")
VALID_MODES = PRIMARY_MODES + EXTRA_MODE_KEYS
STATIC_VIEWS = ("clock", "stats", "pomo", "ai", "weather", "locked", "off")
CAROUSEL_INTERVAL_SEC = 10.0
DEFAULT_ALERT_SEC = 10.0
WELCOME_ANIM_SEC = 2.5
GOODBYE_ANIM_SEC = 2.0
LOCKED_BRIGHTNESS = 10

# 含子页或翻转揭晓的多段页面默认分配更充足的展示秒数，确保 1 轮可看完所有子页
DEFAULT_MODE_DURATIONS: dict[str, int] = {
    "mkt_indices": 14,
    "macro_assets": 14,
    "stock_list": 21,
    "stock_focus": 15,
    "kline_chart": 16,
    "ticker_tape": 15,
    "vocab_card": 18,
    "vocab_brief": 20,
    "spelling_quiz": 18,
    "collocation": 16,
    "confusable_pair": 17,
    "root_affix": 18,
    "lissajous": 16,
    "maze_solver": 15,
}


def default_mode_rule(mode: str) -> dict[str, int]:
    k = str(mode or "clock").strip().lower()
    return {
        "duration": int(DEFAULT_MODE_DURATIONS.get(k, int(CAROUSEL_INTERVAL_SEC))),
        "every": 1,
    }


def normalize_mode_rules(rules: Optional[dict]) -> dict[str, dict[str, int]]:
    out: dict[str, dict[str, int]] = {}
    if not isinstance(rules, dict):
        return out
    for raw_k, raw_v in rules.items():
        k = str(raw_k).strip().lower()
        if not k or not isinstance(raw_v, dict):
            continue
        base = default_mode_rule(k)
        try:
            dur = int(raw_v.get("duration", base["duration"]))
        except Exception:
            dur = base["duration"]
        try:
            every = int(raw_v.get("every", base["every"]))
        except Exception:
            every = base["every"]
        out[k] = {
            "duration": max(3, min(120, dur)),
            "every": max(1, min(20, every)),
        }
    return out


class _LASTINPUTINFO(ctypes.Structure):
    _fields_ = [("cbSize", ctypes.c_uint32), ("dwTime", ctypes.c_uint32)]


def _get_user_idle_seconds() -> float:
    try:
        lii = _LASTINPUTINFO()
        lii.cbSize = ctypes.sizeof(_LASTINPUTINFO)
        if ctypes.windll.user32.GetLastInputInfo(ctypes.byref(lii)):
            tick = ctypes.windll.kernel32.GetTickCount()
            return max(0.0, ((tick - lii.dwTime) & 0xFFFFFFFF) / 1000.0)
    except Exception:
        pass
    return 0.0


def find_stm32_port(preferred_port: str = "AUTO") -> Optional[str]:
    """查找 STM32F103 USB CDC 串口。优先匹配指定端口或 VID=0x0483 / PID=0x5740。"""
    if not SERIAL_AVAILABLE:
        return None
    ports = list(serial.tools.list_ports.comports())
    pref = (preferred_port or "AUTO").strip().upper()
    if pref and pref != "AUTO":
        for p in ports:
            if p.device.upper() == pref:
                return p.device
        return None

    for p in ports:
        if p.vid == STM32_VID and p.pid == STM32_PID:
            return p.device
    for p in ports:
        desc = (p.description or "").upper()
        if "STM32" in desc or "USB SERIAL" in desc or "CDC" in desc:
            return p.device
    return None


class DotMatrixLCDController(QObject):
    """
    STM32F103 128x64 USB 点阵屏全功能控制器：
    - 支持 6 大基础页面单选常驻或多选 10 秒轮播，切换带平滑过渡动画
    - 支持全时段背光亮度渐变与 10 秒纯背光闪烁提醒（番茄钟/久坐/AI Agent 通知）
    - 支持锁屏再见动画 -> 10% 低背光极简锁屏，解锁欢迎动画 -> 恢复显示
    """

    status_changed = pyqtSignal(bool, str)
    modes_changed = pyqtSignal(list)
    active_page_changed = pyqtSignal(str)

    def __init__(
        self,
        port: str = "AUTO",
        power: bool = True,
        brightness: int = 80,
        modes: Optional[list[str]] = None,
        mode_rules: Optional[dict] = None,
        state_provider: Optional[Callable[[], dict]] = None,
        parent=None,
    ):
        super().__init__(parent)
        self._lock = threading.Lock()
        self._preferred_port = port or "AUTO"
        self._power = bool(power)
        self._brightness = max(0, min(100, int(brightness)))
        self._modes = self._sanitize_modes(modes)
        self._mode_rules = normalize_mode_rules(mode_rules)
        self._carousel_idx = 0
        self._carousel_round = 0
        self._mode_visit_counts: dict[str, int] = {}
        self._carousel_last_switch = time.monotonic()
        self._current_emitted_page = ""

        # 状态覆盖层（提醒 / 锁屏 / 动画）
        self._locked = False
        self._anim_kind: Optional[str] = None     # "welcome" | "goodbye"
        self._anim_start = 0.0
        self._anim_dur = 0.0
        self._alert_kind: Optional[str] = None    # "timer" | "ai"
        self._alert_msg = ""
        self._alert_provider = ""
        self._alert_state = ""
        self._alert_brand = ""
        self._alert_start = 0.0
        self._alert_until = 0.0

        self._state_provider = state_provider or (lambda: {})
        self._ui = LCDUiEngine()
        self._hw = HardwareTelemetryProvider()
        self._weather = WeatherProvider()
        self._ai_quota = AIQuotaProvider()
        self._audio = AudioSpectrumProvider()
        self._market = MarketDataProvider()

        self._connected = False
        self._active_port = ""
        self._ser = None
        self._last_sent_key = None
        self._current_bri: Optional[float] = None
        self._last_bri_tick = time.monotonic()
        self._trans_view: Optional[str] = None
        self._trans_prev_frame: Optional[bytes] = None
        self._trans_style = "slide_left"
        self._trans_start = 0.0
        self._trans_dur = 0.0
        self._last_display_frame: Optional[bytes] = None
        self._is_animating = False
        self._cmd_queue: "queue.Queue[tuple]" = queue.Queue()
        self._stop_event = threading.Event()
        self._wake_event = threading.Event()

        self._thread = threading.Thread(target=self._run_loop, name="LCDWorker", daemon=True)
        self._thread.start()

    def _all_valid_modes(self) -> tuple[str, ...]:
        extra = self._ui.get_extra_keys() if hasattr(self, "_ui") else EXTRA_MODE_KEYS
        return PRIMARY_MODES + tuple(k for k in extra if k not in PRIMARY_MODES)

    @staticmethod
    def _sanitize_modes(modes: Optional[list[str]], allowed: Optional[tuple[str, ...]] = None) -> list[str]:
        valid = allowed or VALID_MODES
        cleaned = []
        for m in (modes or ["clock"]):
            k = str(m).strip().lower()
            if k in valid and k not in cleaned:
                cleaned.append(k)
        return cleaned or ["clock"]

    def is_connected(self) -> bool:
        return self._connected

    def get_status_detail(self) -> str:
        return self._active_port or "未连接"

    def is_power_on(self) -> bool:
        return self._power

    def get_modes(self) -> list[str]:
        with self._lock:
            return list(self._modes)

    def get_mode_rules(self) -> dict[str, dict[str, int]]:
        with self._lock:
            return {k: dict(v) for k, v in self._mode_rules.items()}

    def _get_mode_duration_locked(self, mode: str) -> int:
        k = (mode or "clock").lower()
        r = self._mode_rules.get(k)
        if r and "duration" in r:
            return max(3, min(120, int(r["duration"])))
        return int(DEFAULT_MODE_DURATIONS.get(k, int(CAROUSEL_INTERVAL_SEC)))

    def _get_mode_every_locked(self, mode: str) -> int:
        k = (mode or "clock").lower()
        r = self._mode_rules.get(k)
        if r and "every" in r:
            return max(1, min(20, int(r["every"])))
        return 1

    def _advance_carousel_slot_locked(self, modes: list[str], cur_idx: int, cur_round: int) -> tuple[int, int]:
        """按每页设定的轮次周期（1=每轮，2=每两轮，N=每N轮）推进到下一个应展示页面。"""
        n = len(modes)
        if n <= 1:
            return 0, cur_round
        idx = cur_idx
        rnd = cur_round
        for _ in range(n * 25):
            idx += 1
            if idx >= n:
                idx = 0
                rnd += 1
            every = self._get_mode_every_locked(modes[idx])
            if (rnd % every) == 0:
                return idx, rnd
        next_idx = (cur_idx + 1) % n
        return next_idx, (cur_round + 1 if next_idx == 0 else cur_round)

    def set_mode_rules(self, rules: dict):
        cleaned = normalize_mode_rules(rules)
        with self._lock:
            self._mode_rules = cleaned
        self._wake_event.set()

    def get_brightness(self) -> int:
        return self._brightness

    def set_power(self, on: bool):
        with self._lock:
            self._power = bool(on)
            self._last_sent_key = None
        self._wake_event.set()

    def set_port(self, port: str):
        port_clean = (port or "AUTO").strip() or "AUTO"
        with self._lock:
            changed = port_clean.upper() != self._preferred_port.upper()
            self._preferred_port = port_clean
        if changed:
            self._cmd_queue.put(("reconnect",))
            self._wake_event.set()

    def set_brightness(self, brightness: int):
        val = max(0, min(100, int(brightness)))
        with self._lock:
            self._brightness = val
        self._wake_event.set()

    def set_modes(self, modes: list[str]):
        sanitized = self._sanitize_modes(modes, self._all_valid_modes())
        with self._lock:
            self._modes = sanitized
            self._carousel_idx = 0
            self._carousel_round = 0
            self._carousel_last_switch = time.monotonic()
            self._last_sent_key = None
        self.modes_changed.emit(sanitized)
        self._wake_event.set()

    def toggle_mode(self, mode: str) -> list[str]:
        m = (mode or "clock").lower()
        all_valid = self._all_valid_modes()
        if m not in all_valid:
            return self.get_modes()
        with self._lock:
            cur = list(self._modes)
            if m in cur:
                if len(cur) > 1:
                    cur.remove(m)
            else:
                cur.append(m)
            # 按基础顺序整理，保证轮播顺序确定一致
            ordered = [k for k in all_valid if k in cur]
            self._modes = ordered
            self._carousel_idx = 0
            self._carousel_round = 0
            self._carousel_last_switch = time.monotonic()
            self._last_sent_key = None
        self.modes_changed.emit(ordered)
        self._wake_event.set()
        return ordered

    def trigger_alert(
        self,
        kind: str,
        message: str,
        duration_sec: float = DEFAULT_ALERT_SEC,
        ai_provider: str = "",
        ai_state: str = "",
        ai_brand: str = "",
    ):
        """触发全屏提醒（默认 10 秒），支持传入 AI 工具品牌与语义状态，仅背光平滑闪烁。"""
        now = time.monotonic()
        with self._lock:
            if self._locked or not self._power:
                return
            self._alert_kind = "ai" if kind == "ai" else "timer"
            self._alert_msg = (message or "TIME UP! MOVE NOW").upper()
            self._alert_provider = (ai_provider or "").strip().lower()
            self._alert_state = (ai_state or "").strip().lower()
            self._alert_brand = (ai_brand or "").strip().upper()
            self._alert_start = now
            self._alert_until = now + max(1.0, float(duration_sec))
            self._last_sent_key = None
        self._wake_event.set()

    def on_session_lock(self):
        """锁屏触发：播放约 2 秒再见动画后平滑切至 10% 低背光极简锁屏页。"""
        now = time.monotonic()
        with self._lock:
            self._locked = True
            self._alert_kind = None
            self._anim_kind = "goodbye"
            self._anim_start = now
            self._anim_dur = GOODBYE_ANIM_SEC
            self._last_sent_key = None
        self._wake_event.set()

    def on_session_unlock(self):
        """解锁触发：解除锁屏态，播放约 2.5 秒欢迎动画后恢复基础页。"""
        now = time.monotonic()
        with self._lock:
            self._locked = False
            self._anim_kind = "welcome"
            self._anim_start = now
            self._anim_dur = WELCOME_ANIM_SEC
            self._last_sent_key = None
        self._wake_event.set()

    def notify_state_changed(self):
        self._wake_event.set()

    def reload_extras_if_needed(self):
        """打开中控台时按需检查并热重载 lcd_extras.py。"""
        with self._lock:
            reloaded = self._ui.reload_extras_if_needed(force=False)
            if reloaded:
                self._last_sent_key = None
        if reloaded:
            self._wake_event.set()

    def stop(self):
        self._stop_event.set()
        self._wake_event.set()
        self._audio.stop()
        self._weather.stop()
        self._market.stop()
        if self._thread.is_alive():
            self._thread.join(timeout=1.5)
        self._hw.close()
        self._close_serial()

    # ---------------- 内部串口通信线程 ----------------
    def _emit_status(self, connected: bool, detail: str):
        if self._connected != connected or self._active_port != detail:
            self._connected = connected
            self._active_port = detail
            self.status_changed.emit(connected, detail)

    def _close_serial(self):
        if self._ser is not None:
            try:
                self._ser.close()
            except Exception:
                pass
            self._ser = None
        self._last_sent_key = None
        self._current_bri = None
        self._trans_view = None
        self._trans_prev_frame = None
        self._last_display_frame = None

    def _try_connect(self) -> bool:
        if not SERIAL_AVAILABLE:
            self._emit_status(False, "缺 pyserial")
            return False

        with self._lock:
            pref = self._preferred_port
        port = find_stm32_port(pref)
        if not port:
            self._emit_status(False, "未连接")
            return False

        try:
            ser = serial.Serial(port, LCD_BAUDRATE, timeout=0.25, write_timeout=1.0)
            ser.reset_input_buffer()
            for attempt in range(2):
                if self._stop_event.is_set():
                    ser.close()
                    return False
                if attempt:
                    time.sleep(2.2)
                    ser.reset_input_buffer()
                ser.write(b"\nPING\n")
                ser.flush()
                deadline = time.monotonic() + (1.2 if attempt == 0 else 3.0)
                while time.monotonic() < deadline:
                    reply = ser.readline().decode("ascii", "ignore").strip()
                    if reply == "OK PONG":
                        self._ser = ser
                        self._last_sent_key = None
                        self._current_bri = 0.0
                        self._last_bri_tick = time.monotonic()
                        self._emit_status(True, port)
                        return True
            ser.close()
            self._emit_status(False, "握手失败")
            return False
        except Exception as e:
            msg = str(e)
            if "Access is denied" in msg or "PermissionError" in msg:
                self._emit_status(False, f"{port} 已被占用")
            else:
                self._emit_status(False, "连接失败")
            return False

    def _send_frame_packet(self, frame_bytes: bytes, brightness: int) -> bool:
        if self._ser is None:
            return False
        bright = max(0, min(100, int(brightness)))
        payload = bytes([bright]) + frame_bytes
        packet = b"FRAME\n" + payload + struct.pack("<I", zlib.crc32(payload))
        try:
            self._ser.write(packet)
            self._ser.flush()
            deadline = time.monotonic() + 2.0
            while time.monotonic() < deadline:
                reply = self._ser.readline().decode("ascii", "ignore").strip()
                if reply == "OK FRAME":
                    return True
                if reply.startswith("ERR"):
                    return False
            return False
        except Exception:
            return False

    def _resolve_raw_view(self, now: float) -> tuple[str, int, bytes, bool]:
        """计算当前时刻的目标页面标识、目标背光亮度、原始 1024 字节帧及是否来自轮播步进。"""
        with self._lock:
            power = self._power
            base_bri = self._brightness
            locked = self._locked
            anim_kind = self._anim_kind
            anim_start = self._anim_start
            anim_dur = self._anim_dur
            alert_kind = self._alert_kind
            alert_msg = self._alert_msg
            alert_provider = self._alert_provider
            alert_state = self._alert_state
            alert_brand = self._alert_brand
            alert_start = self._alert_start
            alert_until = self._alert_until
            modes = list(self._modes)
            c_idx = self._carousel_idx
            c_round = self._carousel_round
            c_last = self._carousel_last_switch
            if c_idx >= len(modes):
                c_idx = 0
                self._carousel_idx = 0
            cur_mode = modes[c_idx]
            cur_dur = float(self._get_mode_duration_locked(cur_mode))

        if not power:
            self._audio.set_audio_capture_active(False)
            return "off", 0, b"\x00" * 1024, False

        # 1. 解锁/锁屏过渡动画优先级最高
        if anim_kind is not None:
            self._audio.set_audio_capture_active(False)
            elapsed = now - anim_start
            if elapsed < anim_dur:
                prog = elapsed / max(0.1, anim_dur)
                if anim_kind == "welcome":
                    return "welcome", base_bri, self._ui.render_welcome(prog), False
                fade_p = max(0.0, (prog - 0.30) / 0.70)
                goodbye_bri = int(round(base_bri + (LOCKED_BRIGHTNESS - base_bri) * fade_p))
                return "goodbye", goodbye_bri, self._ui.render_goodbye(prog), False
            with self._lock:
                self._anim_kind = None

        # 2. 锁屏常驻页（固定 10% 低背光）
        if locked:
            self._audio.set_audio_capture_active(False)
            return "locked", LOCKED_BRIGHTNESS, self._ui.render_locked(), False

        # 3. 10 秒全屏提醒页（仅背光平滑闪烁，画面内容稳定不闪烁；四态采用差异化呼吸节奏）
        if alert_kind is not None:
            if now < alert_until:
                self._audio.set_audio_capture_active(False)
                self._market.set_active(False)
                elapsed = max(0.0, now - alert_start)
                if (alert_kind == "ai" and alert_state == "interrupt") or (alert_kind == "timer" and alert_state == "sedentary"):
                    period, low_bri, high_bri = 0.60, max(4, base_bri // 8), 100
                elif alert_kind == "ai" and alert_state == "question":
                    period, low_bri, high_bri = 1.05, max(12, base_bri // 4), max(85, base_bri)
                elif alert_state in ("done", "break"):
                    period, low_bri, high_bri = 1.45, max(24, base_bri // 3), max(85, base_bri)
                else:
                    period, low_bri, high_bri = 0.85, max(6, min(18, base_bri // 5)), max(82, base_bri)
                pulse = 0.5 * (1.0 + math.cos(2.0 * math.pi * elapsed / period))
                flash_bri = int(round(low_bri + (high_bri - low_bri) * pulse))
                frame = self._ui.render_alert(
                    alert_kind,
                    alert_msg,
                    flash_invert=False,
                    ai_provider=alert_provider,
                    ai_state=alert_state,
                    ai_brand=alert_brand,
                )
                return f"alert_{alert_kind}", flash_bri, frame, False
            with self._lock:
                self._alert_kind = None

        # 4. 基础页：单选固定 / 多选按每页自定义秒数与出现轮次间隔推进
        carousel_stepped = False
        if len(modes) > 1 and (now - c_last) >= cur_dur:
            with self._lock:
                next_idx, next_round = self._advance_carousel_slot_locked(modes, c_idx, c_round)
                self._carousel_idx = next_idx
                self._carousel_round = next_round
                self._carousel_last_switch = now
                next_mode = modes[next_idx]
                self._mode_visit_counts[cur_mode] = self._mode_visit_counts.get(cur_mode, 0) + 1
                c_idx = next_idx
                c_last = now
                carousel_stepped = (next_mode != cur_mode)

        active_mode = modes[c_idx]
        with self._lock:
            visit_idx = self._mode_visit_counts.get(active_mode, 0)
        mode_elapsed = max(0.0, now - c_last)

        need_audio = (active_mode == "audio") or (active_mode in self._ui.get_audio_extra_keys())
        self._audio.set_audio_capture_active(need_audio)
        self._market.set_active(active_mode in self._ui.get_finance_extra_keys())

        state = self._build_render_state(active_mode)
        state["mode_elapsed_sec"] = mode_elapsed
        state["mode_visit_idx"] = visit_idx
        if active_mode == "clock":
            return active_mode, base_bri, self._ui.render_clock(state), carousel_stepped
        if active_mode == "stats":
            return active_mode, base_bri, self._ui.render_stats(state), carousel_stepped
        if active_mode == "pomo":
            return active_mode, base_bri, self._ui.render_pomo(state), carousel_stepped
        if active_mode == "pet":
            return active_mode, base_bri, self._ui.render_pet(state), carousel_stepped
        if active_mode == "audio":
            return active_mode, base_bri, self._ui.render_audio(state), carousel_stepped
        if active_mode == "ai":
            return active_mode, base_bri, self._ui.render_ai(state), carousel_stepped
        if active_mode == "weather":
            return active_mode, base_bri, self._ui.render_weather(state), carousel_stepped
        if active_mode in self._ui.get_extra_keys():
            return active_mode, base_bri, self._ui.render_extra(active_mode, state), carousel_stepped
        return "clock", base_bri, self._ui.render_clock(state), carousel_stepped

    def _resolve_active_view(self, now: float) -> tuple[str, int, bytes]:
        """合成页面切换过渡动画与背光亮度平滑渐变，返回最终渲染结果。"""
        view_name, target_bri, raw_frame, carousel_stepped = self._resolve_raw_view(now)
        all_modes = self._all_valid_modes()

        # 1. 页面切换过渡检测
        prev_view = self._trans_view
        if prev_view is None:
            self._trans_view = view_name
            self._trans_dur = 0.0
        elif view_name != prev_view:
            self._trans_view = view_name
            if prev_view in all_modes and view_name in all_modes and self._last_display_frame is not None:
                old_i = all_modes.index(prev_view)
                new_i = all_modes.index(view_name)
                if carousel_stepped or new_i > old_i:
                    self._trans_style = "slide_left"
                else:
                    self._trans_style = "slide_right"
                self._trans_prev_frame = self._last_display_frame
                self._trans_start = now
                self._trans_dur = 0.36
            elif view_name.startswith("alert_") and prev_view in all_modes and self._last_display_frame is not None:
                self._trans_style = "curtain_v"
                self._trans_prev_frame = self._last_display_frame
                self._trans_start = now
                self._trans_dur = 0.26
            elif prev_view.startswith("alert_") and view_name in all_modes and self._last_display_frame is not None:
                self._trans_style = "slide_right"
                self._trans_prev_frame = self._last_display_frame
                self._trans_start = now
                self._trans_dur = 0.32
            else:
                self._trans_dur = 0.0
                self._trans_prev_frame = None

        transitioning = False
        if (
            self._trans_dur > 0.0
            and self._trans_prev_frame is not None
            and (now - self._trans_start) < self._trans_dur
        ):
            prog = (now - self._trans_start) / self._trans_dur
            frame_bytes = self._ui.compose_transition(
                self._trans_prev_frame, raw_frame, prog, self._trans_style
            )
            transitioning = True
        else:
            frame_bytes = raw_frame
            self._trans_dur = 0.0
            self._trans_prev_frame = None

        # 2. 背光亮度指数平滑渐变，杜绝亮度跳变
        if self._current_bri is None:
            self._current_bri = float(target_bri)
            self._last_bri_tick = now
        else:
            dt = min(0.25, max(0.005, now - self._last_bri_tick))
            self._last_bri_tick = now
            tau = 0.055 if view_name.startswith("alert_") else 0.14
            alpha = 1.0 - math.exp(-dt / tau)
            next_bri = self._current_bri + (target_bri - self._current_bri) * alpha
            if abs(target_bri - next_bri) < 0.45:
                next_bri = float(target_bri)
            self._current_bri = max(0.0, min(100.0, next_bri))

        eff_bright = int(round(self._current_bri))
        ramping_bri = abs(target_bri - self._current_bri) >= 0.45

        # 息屏渐变期间保持最后一帧画面直至亮度归零
        if view_name == "off" and self._current_bri >= 0.45 and self._last_display_frame is not None:
            frame_bytes = self._last_display_frame
        else:
            self._last_display_frame = frame_bytes

        self._is_animating = transitioning or ramping_bri
        return view_name, eff_bright, frame_bytes

    def _build_render_state(self, active_mode: str) -> dict:
        ext = self._state_provider() or {}
        if active_mode == "clock":
            tc, icon = self._weather.get()
            ext["weather_temp_c"] = tc
            ext["weather_icon"] = icon
        elif active_mode == "weather":
            ext["weather_forecast"] = self._weather.get_forecast()
        elif active_mode in ("stats", "ecg"):
            ext["hw"] = self._hw.sample()
        elif active_mode == "pet":
            ext["user_idle_sec"] = _get_user_idle_seconds()
            _, playing, _, _ = self._audio.get()
            ext["audio_playing"] = playing
        elif active_mode == "audio" or active_mode in self._ui.get_audio_extra_keys():
            title, playing, bands, peaks = self._audio.get()
            ext["audio_title"] = title
            ext["audio_playing"] = playing
            ext["audio_bands"] = bands
            ext["audio_peaks"] = peaks
        elif active_mode == "ai":
            ext["ai"] = self._ai_quota.get()
        elif active_mode in self._ui.get_finance_extra_keys():
            ext["market"] = self._market.get()
        return ext

    def _run_loop(self):
        last_reconnect_try = 0.0
        last_render_time = 0.0
        current_view_name = "clock"

        while not self._stop_event.is_set():
            try:
                while True:
                    cmd = self._cmd_queue.get_nowait()
                    if cmd[0] == "reconnect":
                        self._close_serial()
                        last_reconnect_try = 0.0
            except queue.Empty:
                pass

            now = time.monotonic()
            if self._ser is None:
                self._audio.set_audio_capture_active(False)
                if now - last_reconnect_try >= 3.0:
                    last_reconnect_try = now
                    self._try_connect()
                self._wake_event.wait(timeout=0.5)
                self._wake_event.clear()
                continue

            anim_view = self._is_animating or (current_view_name not in STATIC_VIEWS)
            min_interval = 0.055 if anim_view else 0.35

            woke = self._wake_event.is_set()
            self._wake_event.clear()
            if woke or self._last_sent_key is None or (now - last_render_time >= min_interval):
                last_render_time = now
                try:
                    view_name, eff_bright, frame_bytes = self._resolve_active_view(now)
                except Exception:
                    view_name, eff_bright, frame_bytes = current_view_name, 0, b"\x00" * 1024

                current_view_name = view_name
                if view_name != self._current_emitted_page:
                    self._current_emitted_page = view_name
                    self.active_page_changed.emit(view_name)

                key = (eff_bright, frame_bytes)
                if key != self._last_sent_key:
                    ok = self._send_frame_packet(frame_bytes, eff_bright)
                    if ok:
                        self._last_sent_key = key
                    else:
                        self._close_serial()
                        self._emit_status(False, "未连接")
                        last_reconnect_try = now

            anim_wait = self._is_animating or (current_view_name not in STATIC_VIEWS)
            wait_s = 0.05 if anim_wait else 0.25
            self._wake_event.wait(timeout=wait_s)
