import ctypes
import queue
import shutil
import struct
import threading
import time
import zlib
from datetime import datetime
from typing import Callable, Optional

from PIL import Image, ImageDraw, ImageFont, ImageOps
from PyQt6.QtCore import QObject, pyqtSignal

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


def encode_frame_1bpp(im: Image.Image) -> bytes:
    """将 128x64 PIL 图像编码为 STM32 协议的 1024 字节 1bpp 位图（黑字白底 -> 1 表示点亮/暗像素）。"""
    if im.size != (LCD_WIDTH, LCD_HEIGHT):
        im = im.resize((LCD_WIDTH, LCD_HEIGHT), Image.Resampling.NEAREST)
    return ImageOps.invert(im.convert("L")).convert("1", dither=Image.Dither.NONE).tobytes()


class _SystemMetricsSampler:
    """零子进程开销的 Windows CPU/内存采样器（基于 kernel32 Win32 API）。"""

    class _FILETIME(ctypes.Structure):
        _fields_ = [("dwLowDateTime", ctypes.c_uint32), ("dwHighDateTime", ctypes.c_uint32)]

    class _MEMORYSTATUSEX(ctypes.Structure):
        _fields_ = [
            ("dwLength", ctypes.c_uint32),
            ("dwMemoryLoad", ctypes.c_uint32),
            ("ullTotalPhys", ctypes.c_uint64),
            ("ullAvailPhys", ctypes.c_uint64),
            ("ullTotalPageFile", ctypes.c_uint64),
            ("ullAvailPageFile", ctypes.c_uint64),
            ("ullTotalVirtual", ctypes.c_uint64),
            ("ullAvailVirtual", ctypes.c_uint64),
            ("ullAvailExtendedVirtual", ctypes.c_uint64),
        ]

    def __init__(self):
        self._prev_times = None

    @staticmethod
    def _ft_to_int(ft) -> int:
        return (ft.dwHighDateTime << 32) | ft.dwLowDateTime

    def cpu_percent(self) -> float:
        try:
            idle, kernel, user = self._FILETIME(), self._FILETIME(), self._FILETIME()
            if not ctypes.windll.kernel32.GetSystemTimes(
                ctypes.byref(idle), ctypes.byref(kernel), ctypes.byref(user)
            ):
                return 0.0
            cur = (self._ft_to_int(idle), self._ft_to_int(kernel), self._ft_to_int(user))
            if self._prev_times is None:
                self._prev_times = cur
                return 0.0
            d_idle = cur[0] - self._prev_times[0]
            d_kernel = cur[1] - self._prev_times[1]
            d_user = cur[2] - self._prev_times[2]
            self._prev_times = cur
            total = d_kernel + d_user
            if total <= 0:
                return 0.0
            busy = max(0, total - d_idle)
            return min(100.0, max(0.0, busy * 100.0 / total))
        except Exception:
            return 0.0

    def ram_percent(self) -> float:
        try:
            mem = self._MEMORYSTATUSEX()
            mem.dwLength = ctypes.sizeof(self._MEMORYSTATUSEX)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(mem)):
                return float(mem.dwMemoryLoad)
        except Exception:
            pass
        return 0.0

    @staticmethod
    def disk_percent() -> float:
        try:
            usage = shutil.disk_usage("C:\\")
            if usage.total > 0:
                return usage.used * 100.0 / usage.total
        except Exception:
            pass
        return 0.0


def _load_font(size: int, mono: bool = False):
    candidates = (
        ["consola.ttf", "lucon.ttf", "cour.ttf", "msyh.ttc"]
        if mono
        else ["msyh.ttc", "simhei.ttf", "segoeui.ttf", "arial.ttf"]
    )
    for name in candidates:
        try:
            return ImageFont.truetype(name, size)
        except Exception:
            continue
    return ImageFont.load_default()


class LCDFrameRenderer:
    """128x64 点阵屏内置模式渲染器（白底 255 / 黑色前景 0）。"""

    def __init__(self):
        self._metrics = _SystemMetricsSampler()
        self._f_huge = _load_font(26, mono=True)
        self._f_big = _load_font(20, mono=True)
        self._f_med = _load_font(12, mono=False)
        self._f_small = _load_font(10, mono=True)

    def render(self, mode: str, state: dict) -> bytes:
        mode = (mode or "clock").lower()
        if mode == "off":
            return b"\x00" * 1024

        im = Image.new("L", (LCD_WIDTH, LCD_HEIGHT), 255)
        d = ImageDraw.Draw(im)

        if mode == "clock":
            now = datetime.now()
            weekdays = ("MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN")
            d.text((2, 1), now.strftime("%Y-%m-%d"), font=self._f_small, fill=0)
            d.text((104, 1), weekdays[now.weekday()], font=self._f_small, fill=0)
            d.line((0, 13, 127, 13), fill=0, width=1)
            time_str = now.strftime("%H:%M:%S")
            d.text((4, 21), time_str, font=self._f_big, fill=0)
            d.line((0, 50, 127, 50), fill=0, width=1)
            light_str = f"LAMP:{state.get('light_bri', 85)}%" if state.get("light_on", True) else "LAMP:OFF"
            pomo_str = f"POMO:{state.get('pomo_str', '25:00')}"
            d.text((2, 53), light_str, font=self._f_small, fill=0)
            d.text((66, 53), pomo_str, font=self._f_small, fill=0)

        elif mode == "stats":
            cpu = self._metrics.cpu_percent()
            ram = self._metrics.ram_percent()
            disk = self._metrics.disk_percent()
            d.text((2, 1), "PC MONITOR", font=self._f_small, fill=0)
            d.text((88, 1), datetime.now().strftime("%H:%M"), font=self._f_small, fill=0)
            d.line((0, 13, 127, 13), fill=0, width=1)
            lines = [
                f"CPU  {cpu:5.1f}%",
                f"RAM  {ram:5.1f}%",
                f"DISK {disk:5.1f}%",
            ]
            for idx, txt in enumerate(lines):
                y = 17 + idx * 14
                d.text((4, y), txt, font=self._f_small, fill=0)
                val = (cpu, ram, disk)[idx]
                bar_x = 76
                bar_w = 48
                d.rectangle((bar_x, y + 2, bar_x + bar_w, y + 9), outline=0, fill=255)
                fill_w = int(bar_w * max(0.0, min(100.0, val)) / 100.0)
                if fill_w > 0:
                    d.rectangle((bar_x, y + 2, bar_x + fill_w, y + 9), fill=0)

        elif mode == "pomo":
            pomo_str = state.get("pomo_str", "30:00")
            pomo_state = state.get("pomo_state", "idle")
            pomo_phase = state.get("pomo_phase", "focus")
            rem = max(0, int(state.get("pomo_remaining", 1800)))
            tot = max(1, int(state.get("pomo_total", 1800)))
            if pomo_state == "paused":
                tag = "PAUSED"
            elif pomo_state == "running":
                tag = "BREAK" if pomo_phase == "break" else "FOCUS"
            else:
                tag = "READY"

            title = "REST" if pomo_phase == "break" else "POMODORO"
            d.text((2, 1), title, font=self._f_small, fill=0)
            d.text((86, 1), tag, font=self._f_small, fill=0)
            d.line((0, 13, 127, 13), fill=0, width=1)
            d.text((24, 18), pomo_str, font=self._f_huge, fill=0)

            pct = max(0.0, min(1.0, (tot - rem) / tot))
            d.rectangle((4, 51, 123, 59), outline=0, fill=255)
            fill_w = int(119 * pct)
            if fill_w > 0:
                d.rectangle((4, 51, 4 + fill_w, 59), fill=0)

        return encode_frame_1bpp(im)


class DotMatrixLCDController(QObject):
    """
    STM32F103 128x64 USB 点阵屏控制器。
    后台单线程异步发送 CRC32 帧，主线程零阻塞；仅在画面或亮度变化时下发串口帧。
    """

    status_changed = pyqtSignal(bool, str)   # connected, detail ("COM5" / "未连接" / error)
    mode_changed = pyqtSignal(str)

    def __init__(
        self,
        port: str = "AUTO",
        auto_connect: bool = True,
        brightness: int = 80,
        mode: str = "clock",
        state_provider: Optional[Callable[[], dict]] = None,
        parent=None,
    ):
        super().__init__(parent)
        self._lock = threading.Lock()
        self._preferred_port = port or "AUTO"
        self._enabled = bool(auto_connect)
        self._brightness = max(0, min(100, int(brightness)))
        self._mode = mode or "clock"
        self._state_provider = state_provider or (lambda: {})
        self._renderer = LCDFrameRenderer()

        self._connected = False
        self._active_port = ""
        self._ser = None
        self._last_sent_key = None
        self._cmd_queue: "queue.Queue[tuple]" = queue.Queue()
        self._stop_event = threading.Event()
        self._wake_event = threading.Event()

        self._thread = threading.Thread(target=self._run_loop, name="LCDWorker", daemon=True)
        self._thread.start()

    def is_connected(self) -> bool:
        return self._connected

    def get_status_detail(self) -> str:
        return self._active_port or ("未连接" if self._enabled else "已停用")

    def is_enabled(self) -> bool:
        return self._enabled

    def get_mode(self) -> str:
        return self._mode

    def get_brightness(self) -> int:
        return self._brightness

    def set_enabled(self, enabled: bool):
        with self._lock:
            self._enabled = bool(enabled)
            self._last_sent_key = None
        self._cmd_queue.put(("sync_enable", bool(enabled)))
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

    def set_mode(self, mode: str):
        mode = (mode or "clock").lower()
        with self._lock:
            self._mode = mode
            self._last_sent_key = None
        self.mode_changed.emit(mode)
        self._wake_event.set()

    def notify_state_changed(self):
        """外部状态（如番茄钟/挂灯）变化时主动触发一次刷新检查。"""
        with self._lock:
            if self._mode in ("pomo", "clock") and self._enabled and self._connected:
                self._wake_event.set()

    def stop(self):
        self._stop_event.set()
        self._wake_event.set()
        if self._thread.is_alive():
            self._thread.join(timeout=1.5)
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

    def _run_loop(self):
        last_reconnect_try = 0.0
        last_render_time = 0.0

        while not self._stop_event.is_set():
            # 处理控制命令
            try:
                while True:
                    cmd = self._cmd_queue.get_nowait()
                    if cmd[0] == "sync_enable":
                        if not cmd[1]:
                            # 断开前如已连接，顺手熄灭画面并释放串口供其他程序使用
                            if self._ser is not None:
                                self._send_frame_packet(b"\x00" * 1024, 0)
                            self._close_serial()
                            self._emit_status(False, "已停用")
                    elif cmd[0] == "reconnect":
                        self._close_serial()
                        last_reconnect_try = 0.0
            except queue.Empty:
                pass

            with self._lock:
                enabled = self._enabled
                mode = self._mode
                brightness = self._brightness

            if not enabled:
                self._wake_event.wait(timeout=1.0)
                self._wake_event.clear()
                continue

            now = time.monotonic()
            if self._ser is None:
                if now - last_reconnect_try >= 3.0:
                    last_reconnect_try = now
                    self._try_connect()
                self._wake_event.wait(timeout=0.5)
                self._wake_event.clear()
                continue

            # 节流渲染：定时刷新 1s，外部唤醒或尚无已发送帧时立即刷新
            woke = self._wake_event.is_set()
            self._wake_event.clear()
            if woke or self._last_sent_key is None or (now - last_render_time >= 1.0):
                last_render_time = now
                eff_bright = 0 if mode == "off" else brightness
                try:
                    state = self._state_provider() if mode != "off" else {}
                    frame_bytes = self._renderer.render(mode, state)
                except Exception:
                    frame_bytes = b"\x00" * 1024

                key = (eff_bright, frame_bytes)
                if key != self._last_sent_key:
                    ok = self._send_frame_packet(frame_bytes, eff_bright)
                    if ok:
                        self._last_sent_key = key
                    else:
                        self._close_serial()
                        self._emit_status(False, "连接断开")
                        last_reconnect_try = now

            self._wake_event.wait(timeout=0.25)
