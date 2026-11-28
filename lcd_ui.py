import importlib
import math
import os
import random
import time
from datetime import datetime
from PIL import Image, ImageDraw, ImageFont

import lcd_extras
from ai_alert_ui import render_alert_frame


LCD_WIDTH = 128
LCD_HEIGHT = 64

# ------------------------------------------------------------------------------
# 1. 方正等线硬朗 1-bit 像素字库（带 ° 摄氏度圆圈 & 小写 s 用于 M/s）
# ------------------------------------------------------------------------------

FONT_5X7 = {
    "A": ["01110", "10001", "10001", "11111", "10001", "10001", "10001"],
    "B": ["11110", "10001", "10001", "11110", "10001", "10001", "11110"],
    "C": ["01111", "10000", "10000", "10000", "10000", "10000", "01111"],
    "D": ["11110", "10001", "10001", "10001", "10001", "10001", "11110"],
    "E": ["11111", "10000", "10000", "11110", "10000", "10000", "11111"],
    "F": ["11111", "10000", "10000", "11110", "10000", "10000", "10000"],
    "G": ["01111", "10000", "10000", "10111", "10001", "10001", "01111"],
    "H": ["10001", "10001", "10001", "11111", "10001", "10001", "10001"],
    "I": ["11111", "00100", "00100", "00100", "00100", "00100", "11111"],
    "J": ["00111", "00010", "00010", "00010", "10010", "10010", "01100"],
    "K": ["10001", "10010", "10100", "11000", "10100", "10010", "10001"],
    "L": ["10000", "10000", "10000", "10000", "10000", "10000", "11111"],
    "M": ["10001", "11011", "10101", "10101", "10001", "10001", "10001"],
    "N": ["10001", "11001", "10101", "10011", "10001", "10001", "10001"],
    "O": ["11111", "10001", "10001", "10001", "10001", "10001", "11111"],
    "P": ["11110", "10001", "10001", "11110", "10000", "10000", "10000"],
    "Q": ["11111", "10001", "10001", "10001", "10101", "10010", "11101"],
    "R": ["11110", "10001", "10001", "11110", "10100", "10010", "10001"],
    "S": ["01111", "10000", "10000", "01110", "00001", "00001", "11110"],
    "T": ["11111", "00100", "00100", "00100", "00100", "00100", "00100"],
    "U": ["10001", "10001", "10001", "10001", "10001", "10001", "11111"],
    "V": ["10001", "10001", "10001", "10001", "10001", "01010", "00100"],
    "W": ["10001", "10001", "10001", "10101", "10101", "11011", "10001"],
    "X": ["10001", "10001", "01010", "00100", "01010", "10001", "10001"],
    "Y": ["10001", "10001", "01010", "00100", "00100", "00100", "00100"],
    "Z": ["11111", "00001", "00010", "00100", "01000", "10000", "11111"],
    "0": ["11111", "10001", "10011", "10101", "11001", "10001", "11111"],
    "1": ["00100", "01100", "00100", "00100", "00100", "00100", "11111"],
    "2": ["11111", "00001", "00001", "11111", "10000", "10000", "11111"],
    "3": ["11111", "00001", "00001", "01111", "00001", "00001", "11111"],
    "4": ["10001", "10001", "10001", "11111", "00001", "00001", "00001"],
    "5": ["11111", "10000", "10000", "11111", "00001", "00001", "11111"],
    "6": ["11111", "10000", "10000", "11111", "10001", "10001", "11111"],
    "7": ["11111", "00001", "00001", "00010", "00100", "00100", "00100"],
    "8": ["11111", "10001", "10001", "11111", "10001", "10001", "11111"],
    "9": ["11111", "10001", "10001", "11111", "00001", "00001", "11111"],
    ":": ["00", "11", "11", "00", "11", "11", "00"],
    "-": ["000", "000", "000", "111", "000", "000", "000"],
    ".": ["00", "00", "00", "00", "00", "11", "11"],
    ",": ["00", "00", "00", "00", "00", "01", "10"],
    "/": ["001", "001", "010", "010", "100", "100", "000"],
    "%": ["11001", "11010", "00010", "00100", "01000", "01011", "10011"],
    "!": ["1", "1", "1", "1", "1", "0", "1"],
    "?": ["01110", "10001", "00010", "00100", "00100", "00000", "00100"],
    "&": ["01100", "10010", "10100", "01000", "10101", "10010", "01101"],
    " ": ["00", "00", "00", "00", "00", "00", "00"],
    "+": ["000", "010", "111", "010", "000", "000", "000"],
    ">": ["1000", "0100", "0010", "0001", "0010", "0100", "1000"],
    "(": ["01", "10", "10", "10", "10", "10", "01"],
    ")": ["10", "01", "01", "01", "01", "01", "10"],
    "'": ["1", "1", "0", "0", "0", "0", "0"],
    "_": ["0000", "0000", "0000", "0000", "0000", "0000", "1111"],
    "°": ["111", "101", "111", "000", "000", "000", "000"],
    "s": ["0000", "0000", "0111", "1000", "0110", "0001", "1110"],
    "z": ["0000", "0000", "1111", "0010", "0100", "1000", "1111"],
}


def draw_px_text(draw: ImageDraw.ImageDraw, x: int, y: int, text: str, scale: int = 1, fill: int = 1, spacing: int = 1) -> int:
    cx = x
    for ch in text:
        glyph = FONT_5X7.get(ch) or FONT_5X7.get(ch.upper(), FONT_5X7[" "])
        w = len(glyph[0])
        for row_i, row in enumerate(glyph):
            for col_i, bit in enumerate(row):
                if bit == "1":
                    if scale == 1:
                        draw.point((cx + col_i, y + row_i), fill=fill)
                    else:
                        draw.rectangle(
                            (cx + col_i * scale, y + row_i * scale,
                             cx + (col_i + 1) * scale - 1, y + (row_i + 1) * scale - 1),
                            fill=fill,
                        )
        cx += w * scale + spacing * scale
    return cx


def px_text_width(text: str, scale: int = 1, spacing: int = 1) -> int:
    if not text:
        return 0
    total = 0
    for ch in text:
        glyph = FONT_5X7.get(ch) or FONT_5X7.get(ch.upper(), FONT_5X7[" "])
        total += len(glyph[0]) * scale + spacing * scale
    return total - spacing * scale


def _load_cjk_font():
    for path in (r"C:\Windows\Fonts\simsun.ttc", r"C:\Windows\Fonts\mingliub.ttc"):
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, 12)
            except Exception:
                pass
    return ImageFont.load_default()


_CJK_FONT_12 = _load_cjk_font()


def measure_mixed_text_width(text: str) -> int:
    if not text:
        return 0
    if all(ord(c) < 128 for c in text):
        return px_text_width(text, scale=1)
    tmp = Image.new("L", (1024, 16), 0)
    td = ImageDraw.Draw(tmp)
    td.fontmode = "1"
    td.text((0, 0), text, font=_CJK_FONT_12, fill=255)
    bbox = tmp.getbbox()
    return bbox[2] if bbox else len(text) * 8


def draw_mixed_text_scrolled(im: Image.Image, x: int, y: int, text: str, scroll_px: int = 0, fill: int = 1):
    """混合英文等线点阵与 SimSun 12px 无抗锯齿中文点阵，支持长歌名丝滑水平滚动。"""
    if not text:
        return
    if all(ord(c) < 128 for c in text):
        tw = px_text_width(text, scale=1)
        if tw <= LCD_WIDTH - x * 2:
            draw_px_text(ImageDraw.Draw(im), x, y + 2, text, scale=1, fill=fill)
            return
        # 跑马灯拼接
        gap = 24
        full = text + "   "
        loop_w = px_text_width(full, scale=1) + gap
        off = scroll_px % max(1, loop_w)
        # 在临时裁剪行绘制后粘贴
        row_im = Image.new("1", (LCD_WIDTH, 13), 0)
        rd = ImageDraw.Draw(row_im)
        draw_px_text(rd, x - off, 2, text, scale=1, fill=1)
        draw_px_text(rd, x - off + loop_w, 2, text, scale=1, fill=1)
        _blit_1bpp(im, row_im, 0, y, fill=fill)
        return

    # 含中文：用 SimSun 12px 二值点阵渲染完整滚动长条
    loop_str = text + "    "
    tmp_w = min(2048, max(256, len(loop_str) * 14))
    tmp = Image.new("L", (tmp_w, 16), 0)
    td = ImageDraw.Draw(tmp)
    td.fontmode = "1"
    td.text((0, 0), text, font=_CJK_FONT_12, fill=255)
    bbox = tmp.getbbox()
    content_w = bbox[2] if bbox else 0
    if content_w <= LCD_WIDTH - x * 2:
        tpx = tmp.load()
        opx = im.load()
        for yy in range(min(13, LCD_HEIGHT - y)):
            for xx in range(min(content_w + 1, LCD_WIDTH - x)):
                if tpx[xx, yy] > 128:
                    opx[x + xx, y + yy] = fill
        return

    gap = 24
    period = content_w + gap
    off = scroll_px % period
    tpx = tmp.load()
    opx = im.load()
    for screen_x in range(x, LCD_WIDTH - 1):
        src_x = (screen_x - x + off) % period
        if src_x < content_w:
            for yy in range(min(13, LCD_HEIGHT - y)):
                if tpx[src_x, yy] > 128:
                    opx[screen_x, y + yy] = fill


def _blit_1bpp(dst: Image.Image, src: Image.Image, dx: int, dy: int, fill: int = 1):
    spx = src.load()
    dpx = dst.load()
    for yy in range(src.height):
        ty = dy + yy
        if 0 <= ty < dst.height:
            for xx in range(src.width):
                tx = dx + xx
                if 0 <= tx < dst.width and spx[xx, yy]:
                    dpx[tx, ty] = fill


# ------------------------------------------------------------------------------
# 2. 方正等线厚笔画几何大数字
# ------------------------------------------------------------------------------

_SEGMENTS = {
    "0": "abcdef", "1": "bc", "2": "abged", "3": "abgcd", "4": "fgbc",
    "5": "afgcd", "6": "afedcg", "7": "abc", "8": "abcdefg", "9": "abcdfg",
}


def draw_block_digit(draw: ImageDraw.ImageDraw, x: int, y: int, ch: str, w: int, h: int, t: int, fill: int = 1):
    if ch == "1":
        cx = x + (w - t) // 2
        draw.rectangle((cx, y, cx + t - 1, y + h - 1), fill=fill)
        return
    segs = _SEGMENTS.get(ch, "")
    mid_y = y + (h - t) // 2
    if "a" in segs:
        draw.rectangle((x, y, x + w - 1, y + t - 1), fill=fill)
    if "d" in segs:
        draw.rectangle((x, y + h - t, x + w - 1, y + h - 1), fill=fill)
    if "g" in segs:
        draw.rectangle((x, mid_y, x + w - 1, mid_y + t - 1), fill=fill)
    if "f" in segs:
        draw.rectangle((x, y, x + t - 1, mid_y + t - 1), fill=fill)
    if "b" in segs:
        draw.rectangle((x + w - t, y, x + w - 1, mid_y + t - 1), fill=fill)
    if "e" in segs:
        draw.rectangle((x, mid_y, x + t - 1, y + h - 1), fill=fill)
    if "c" in segs:
        draw.rectangle((x + w - t, mid_y, x + w - 1, y + h - 1), fill=fill)


def draw_block_time(draw: ImageDraw.ImageDraw, x: int, y: int, text: str, w: int, h: int, t: int, gap: int = 3, fill: int = 1) -> int:
    cx = x
    for ch in text:
        if ch == ":":
            top_y = y + h // 3 - t // 2
            bot_y = y + (2 * h) // 3 - t // 2
            draw.rectangle((cx, top_y, cx + t - 1, top_y + t - 1), fill=fill)
            draw.rectangle((cx, bot_y, cx + t - 1, bot_y + t - 1), fill=fill)
            cx += t + gap
        else:
            draw_block_digit(draw, cx, y, ch, w, h, t, fill=fill)
            cx += w + gap
    return cx - gap


# ------------------------------------------------------------------------------
# 3. 像素图标 & 官方 Anthropic Claude Code Clawd 精灵引擎
# ------------------------------------------------------------------------------

WEATHER_SPRITES = {
    "sun": [
        "0000100000",
        "0100100100",
        "0011111000",
        "1111111110",
        "0011111000",
        "0100100100",
    ],
    "cloud_sun": [
        "0010100000",
        "0111100000",
        "0011011100",
        "0110111110",
        "0001111111",
        "0000111110",
    ],
    "cloud": [
        "0001110000",
        "0111111000",
        "1111111110",
        "1111111111",
        "0111111110",
        "0000000000",
    ],
    "rain": [
        "0011110000",
        "0111111100",
        "1111111110",
        "0111111100",
        "0100100100",
        "1001001000",
    ],
    "storm": [
        "0011110000",
        "0111111100",
        "1111111110",
        "0001110000",
        "0011000000",
        "0001100000",
    ],
    "snow": [
        "0011110000",
        "0111111100",
        "1111111110",
        "0100100100",
        "0000000000",
        "0010010010",
    ],
}

BELL_ICON = [
    "0000110000",
    "0001111000",
    "0011111100",
    "0011111100",
    "0011111100",
    "0111111110",
    "1111111111",
    "0000000000",
    "0001111000",
    "0000110000",
]

LOCK_ICON = [
    "00111100",
    "01000010",
    "01000010",
    "01000010",
    "11111111",
    "11100111",
    "11100111",
    "11111111",
    "11111111",
    "11111111",
]

HEART_ICON = [
    "01010",
    "11111",
    "11111",
    "01110",
    "00100",
]

NOTE_ICON = [
    "00110",
    "00101",
    "00100",
    "01100",
    "11100",
    "01000",
]

SPARKLE_ICON = [
    "00100",
    "00100",
    "11011",
    "00100",
    "00100",
]

COFFEE_ICON = [
    "1111100",
    "1111111",
    "1111101",
    "1111111",
    "0111000",
]

MINI_PC_ICON = [
    "111111111",
    "100000001",
    "101101101",
    "100000001",
    "111111111",
    "001111100",
]


def draw_sprite(draw: ImageDraw.ImageDraw, x: int, y: int, rows: list[str], scale: int = 1, fill: int = 1):
    for r, row in enumerate(rows):
        for c, ch in enumerate(row):
            if ch == "1":
                if scale == 1:
                    draw.point((x + c, y + r), fill=fill)
                else:
                    draw.rectangle(
                        (x + c * scale, y + r * scale, x + (c + 1) * scale - 1, y + (r + 1) * scale - 1),
                        fill=fill,
                    )


def draw_official_clawd(
    draw: ImageDraw.ImageDraw,
    x: int,
    y: int,
    w: int = 40,
    h: int = 25,
    fill: int = 1,
    blink: bool = False,
    leg_phase: int = 0,
    wave_dir: int = 0,
    look_offset: int = 0,
    eye_style: str = "normal",
    squish: int = 0,
):
    """
    基于 Anthropic Claude Code Mascot (Clawd) 官方 SVG 精准比例绘制，支持多种神态与动作：
    原始坐标域 x:[0..24], y:[5..20] (宽高比 24:15)
    - wave_dir: -1 左手举 / +1 右手举 / 2 双手高举
    - eye_style: "normal" | "blink" | "happy" | "sleep" | "wide" | "focus"
    - squish: +1 蹲坐压扁 / -1 伸展拉高
    """
    eff_y = y + squish * 2
    eff_h = max(16, h - squish * 2)

    def sx(vx: float) -> int:
        return x + int(round(vx * w / 24.0))

    def sy(vy: float) -> int:
        return eff_y + int(round((vy - 5.0) * eff_h / 15.0))

    bg = 0 if fill else 1

    # 1. 主体
    draw.rectangle((sx(3), sy(5), sx(21) - 1, sy(17.1) - 1), fill=fill)

    # 2. 左右小手臂 (支持 wave_dir: -1 左手举 / +1 右手举 / 2 双手高举)
    l_dy = -2.6 if (wave_dir < 0 or wave_dir == 2) else 0.0
    r_dy = -2.6 if (wave_dir > 0 or wave_dir == 2) else 0.0
    draw.rectangle((sx(0), sy(10.95 + l_dy), max(sx(0), sx(3) - 1), max(sy(10.95 + l_dy), sy(14.05 + l_dy) - 1)), fill=fill)
    draw.rectangle((sx(21), sy(10.95 + r_dy), max(sx(21), sx(24) - 1), max(sy(10.95 + r_dy), sy(14.05 + r_dy) - 1)), fill=fill)

    # 3. 四条腿 (蹲坐时收短，走路时两两交替抬脚)
    legs = [(4.487, 6.0), (7.488, 9.0), (15.0, 16.513), (18.0, 19.513)]
    for idx, (lx0, lx1) in enumerate(legs):
        lift = -1.2 if squish > 0 else 0.0
        if leg_phase == 1 and idx in (0, 2):
            lift = -1.2
        elif leg_phase == 2 and idx in (1, 3):
            lift = -1.2
        rx0, ry0 = sx(lx0), sy(17.0)
        rx1, ry1 = max(rx0, sx(lx1) - 1), max(ry0, sy(20.0 + lift) - 1)
        draw.rectangle((rx0, ry0, rx1, ry1), fill=fill)

    # 4. 双眼造型
    style = "blink" if blink else (eye_style or "normal")
    eye_y0 = sy(8.10)
    eye_y1 = max(eye_y0, sy(10.95) - 1)
    mid_y = (eye_y0 + eye_y1) // 2
    lx_a = sx(6.0) + look_offset
    lx_b = max(lx_a, sx(7.49) - 1 + look_offset)
    rx_a = sx(16.51) + look_offset
    rx_b = max(rx_a, sx(18.0) - 1 + look_offset)

    if style in ("blink", "sleep"):
        draw.line((sx(5.6) + look_offset, mid_y, sx(7.8) + look_offset, mid_y), fill=bg)
        draw.line((sx(16.2) + look_offset, mid_y, sx(18.4) + look_offset, mid_y), fill=bg)
    elif style == "happy":
        # 弯弯开心眼 ^ ^
        for ex0, ex1 in ((sx(5.6) + look_offset, sx(8.0) + look_offset), (sx(16.0) + look_offset, sx(18.4) + look_offset)):
            em = (ex0 + ex1) // 2
            draw.line((ex0, eye_y1, em, eye_y0), fill=bg)
            draw.line((em, eye_y0, ex1, eye_y1), fill=bg)
    elif style == "wide":
        draw.rectangle((lx_a - 1, max(eff_y + 2, eye_y0 - 1), lx_b + 1, eye_y1 + 1), fill=bg)
        draw.rectangle((rx_a - 1, max(eff_y + 2, eye_y0 - 1), rx_b + 1, eye_y1 + 1), fill=bg)
    elif style == "focus":
        # 专注斜眼 > <
        draw.line((lx_a, eye_y0, lx_b + 1, mid_y), fill=bg)
        draw.line((lx_b + 1, mid_y, lx_a, eye_y1), fill=bg)
        draw.line((rx_b, eye_y0, rx_a - 1, mid_y), fill=bg)
        draw.line((rx_a - 1, mid_y, rx_b, eye_y1), fill=bg)
    else:
        draw.rectangle((lx_a, eye_y0, lx_b, eye_y1), fill=bg)
        draw.rectangle((rx_a, eye_y0, rx_b, eye_y1), fill=bg)


# ------------------------------------------------------------------------------
# 4. 11 页面渲染引擎
# ------------------------------------------------------------------------------

class LCDUiEngine:
    WEEKDAYS = ("MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN")

    def __init__(self):
        now = time.monotonic()
        self._pet_x = 44.0
        self._pet_dir = 1
        self._pet_pause_until = 0.0
        self._pet_last_tick = now
        self._pet_state = "walk"
        self._pet_state_until = now + 5.0
        self._pet_state_idx = 0
        self._audio_title_since = now
        self._audio_last_title = ""

        self._extra_helpers = {
            "draw_px_text": draw_px_text,
            "px_text_width": px_text_width,
            "draw_block_time": draw_block_time,
            "draw_sprite": draw_sprite,
            "draw_official_clawd": draw_official_clawd,
            "draw_mixed_text_scrolled": draw_mixed_text_scrolled,
            "bell_icon": BELL_ICON,
        }
        self._extras_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "lcd_extras.py")
        self._extras_mtime = 0.0
        self._extras = None
        self.reload_extras_if_needed(force=True)

    def reload_extras_if_needed(self, force: bool = False) -> bool:
        """仅在强制初始化或打开控制台时检测 lcd_extras.py 变更并安全热重载。"""
        try:
            mtime = os.path.getmtime(self._extras_path)
        except OSError:
            return False
        if force or mtime > self._extras_mtime:
            try:
                if not force:
                    importlib.reload(lcd_extras)
                self._extras = lcd_extras.ExtraSceneRenderer(self._extra_helpers)
                self._extras_mtime = mtime
                return True
            except Exception:
                # 编辑保存一半出现语法错误时保留上一份可用实例
                pass
        elif self._extras is not None and hasattr(self._extras, "reload_cet6_if_needed"):
            try:
                return bool(self._extras.reload_cet6_if_needed())
            except Exception:
                pass
        return False

    def get_extra_keys(self) -> tuple[str, ...]:
        return tuple(getattr(lcd_extras, "EXTRA_MODE_KEYS", ()))

    def get_audio_extra_keys(self) -> tuple[str, ...]:
        return tuple(getattr(lcd_extras, "AUDIO_EXTRA_KEYS", ("vu_meter", "joy_division")))

    def get_finance_extra_keys(self) -> tuple[str, ...]:
        return tuple(getattr(lcd_extras, "FINANCE_EXTRA_KEYS", ()))

    def render_extra(self, mode: str, state: dict) -> bytes:
        if self._extras is None:
            return b"\x00" * 1024
        return self._extras.render(mode, state)

    @staticmethod
    def _new_canvas() -> tuple[Image.Image, ImageDraw.ImageDraw]:
        im = Image.new("1", (LCD_WIDTH, LCD_HEIGHT), 0)
        return im, ImageDraw.Draw(im)

    @staticmethod
    def _encode_1bpp(im: Image.Image, invert: bool = False) -> bytes:
        raw = im.tobytes()
        if invert:
            return bytes(b ^ 0xFF for b in raw)
        return raw

    @staticmethod
    def compose_transition(prev_frame: bytes, next_frame: bytes, progress: float, style: str = "slide_left") -> bytes:
        """在两个 128x64 1-bit 帧之间生成平滑过渡帧（横滑推入 / 中央展开）。"""
        p = max(0.0, min(1.0, float(progress)))
        if p >= 1.0:
            return next_frame
        if p <= 0.0:
            return prev_frame

        ease = 1.0 - (1.0 - p) ** 3
        im_old = Image.frombytes("1", (LCD_WIDTH, LCD_HEIGHT), prev_frame)
        im_new = Image.frombytes("1", (LCD_WIDTH, LCD_HEIGHT), next_frame)
        canvas = Image.new("1", (LCD_WIDTH, LCD_HEIGHT), 0)

        if style == "curtain_v":
            canvas.paste(im_old, (0, 0))
            half_h = int(round(32 * ease))
            if half_h > 0:
                y0 = max(0, 32 - half_h)
                y1 = min(LCD_HEIGHT, 32 + half_h)
                canvas.paste(im_new.crop((0, y0, LCD_WIDTH, y1)), (0, y0))
                if half_h < 32:
                    d = ImageDraw.Draw(canvas)
                    d.line((0, y0, LCD_WIDTH - 1, y0), fill=1)
                    d.line((0, y1 - 1, LCD_WIDTH - 1, y1 - 1), fill=1)
        elif style == "slide_right":
            shift = int(round(LCD_WIDTH * ease))
            if shift < LCD_WIDTH:
                canvas.paste(im_old, (shift, 0))
            if shift > 0:
                canvas.paste(im_new, (shift - LCD_WIDTH, 0))
            if 2 <= shift <= LCD_WIDTH - 2:
                d = ImageDraw.Draw(canvas)
                d.line((shift - 1, 0, shift - 1, LCD_HEIGHT - 1), fill=0)
                d.line((shift, 0, shift, LCD_HEIGHT - 1), fill=0)
        else:
            shift = int(round(LCD_WIDTH * ease))
            if shift < LCD_WIDTH:
                canvas.paste(im_old, (-shift, 0))
            if shift > 0:
                canvas.paste(im_new, (LCD_WIDTH - shift, 0))
            seam = LCD_WIDTH - shift
            if 2 <= seam <= LCD_WIDTH - 2:
                d = ImageDraw.Draw(canvas)
                d.line((seam - 1, 0, seam - 1, LCD_HEIGHT - 1), fill=0)
                d.line((seam, 0, seam, LCD_HEIGHT - 1), fill=0)

        return canvas.tobytes()

    @staticmethod
    def _fmt_net_mbps_unit(bps: float) -> tuple[str, float]:
        """统一 M/s 文本（如 '3.4M/s'）与百兆(100Mbps = 12.5MB/s)百分比。"""
        mb_s = max(0.0, bps / (1000.0 * 1000.0))
        if mb_s < 10.0:
            txt = f"{mb_s:.1f}M/s"
        elif mb_s < 100.0:
            txt = f"{mb_s:.0f}M/s"
        else:
            txt = "99+M/s"
        pct = min(100.0, max(0.0, (bps * 8.0 / 100_000_000.0) * 100.0))
        return txt, pct

    @staticmethod
    def _draw_bar(d: ImageDraw.ImageDraw, x0: int, y0: int, x1: int, y1: int, pct: float):
        d.rectangle((x0, y0, x1, y1), outline=1, fill=0)
        span = max(0, x1 - x0)
        fw = int(round(span * max(0.0, min(100.0, pct)) / 100.0))
        if fw > 0:
            d.rectangle((x0, y0, min(x1, x0 + fw), y1), fill=1)

    # ---------------- 基础 6 页 ----------------

    def render_clock(self, state: dict) -> bytes:
        im, d = self._new_canvas()
        now = datetime.now()
        date_str = f"{now.strftime('%Y-%m-%d')} {self.WEEKDAYS[now.weekday()]}"
        draw_px_text(d, 2, 3, date_str, scale=1, fill=1)

        temp_c = state.get("weather_temp_c")
        icon_key = state.get("weather_icon", "cloud_sun")
        temp_str = f"{temp_c}°C" if temp_c is not None else "--°C"
        tw = px_text_width(temp_str, scale=1)
        tx = LCD_WIDTH - 2 - tw
        draw_sprite(d, tx - 12, 3, WEATHER_SPRITES.get(icon_key, WEATHER_SPRITES["cloud_sun"]), scale=1, fill=1)
        draw_px_text(d, tx, 3, temp_str, scale=1, fill=1)

        d.line((0, 12, 127, 12), fill=1)
        draw_block_time(d, 11, 22, now.strftime("%H:%M:%S"), w=13, h=28, t=3, gap=3, fill=1)
        return self._encode_1bpp(im)

    def render_stats(self, state: dict) -> bytes:
        im, d = self._new_canvas()
        hw = state.get("hw", {})

        cpu_p = int(hw.get("cpu_pct", 0))
        cpu_t = hw.get("cpu_temp")
        cpu_w = hw.get("cpu_power")
        cpu_t_str = f"{cpu_t}°C" if cpu_t is not None else "--°C"
        cpu_w_str = f"{int(round(cpu_w))}W" if cpu_w is not None else "--W"

        draw_px_text(d, 2, 2, "CPU", scale=1, fill=1)
        draw_px_text(d, 26, 2, f"{cpu_p}%", scale=1, fill=1)
        draw_px_text(d, 58, 2, cpu_t_str, scale=1, fill=1)
        w_len = px_text_width(cpu_w_str, scale=1)
        draw_px_text(d, 125 - w_len, 2, cpu_w_str, scale=1, fill=1)
        self._draw_bar(d, 2, 11, 125, 13, cpu_p)

        gpu_p = int(hw.get("gpu_pct", 0))
        gpu_t = hw.get("gpu_temp")
        gpu_w = hw.get("gpu_power")
        gpu_t_str = f"{gpu_t}°C" if gpu_t is not None else "--°C"
        gpu_w_str = f"{int(round(gpu_w))}W" if gpu_w is not None else "--W"

        draw_px_text(d, 2, 18, "GPU", scale=1, fill=1)
        draw_px_text(d, 26, 18, f"{gpu_p}%", scale=1, fill=1)
        draw_px_text(d, 58, 18, gpu_t_str, scale=1, fill=1)
        gw_len = px_text_width(gpu_w_str, scale=1)
        draw_px_text(d, 125 - gw_len, 18, gpu_w_str, scale=1, fill=1)
        self._draw_bar(d, 2, 27, 125, 29, gpu_p)

        ram_p = int(hw.get("ram_pct", 0))
        rom_p = int(hw.get("rom_pct", 0))
        draw_px_text(d, 2, 34, f"RAM {ram_p}%", scale=1, fill=1)
        draw_px_text(d, 66, 34, f"ROM {rom_p}%", scale=1, fill=1)
        self._draw_bar(d, 2, 43, 61, 45, ram_p)
        self._draw_bar(d, 66, 43, 125, 45, rom_p)

        netd_txt, netd_pct = self._fmt_net_mbps_unit(float(hw.get("net_down_bps", 0.0)))
        netu_txt, netu_pct = self._fmt_net_mbps_unit(float(hw.get("net_up_bps", 0.0)))
        draw_px_text(d, 2, 50, f"NETD {netd_txt}", scale=1, fill=1)
        draw_px_text(d, 66, 50, f"NETU {netu_txt}", scale=1, fill=1)
        self._draw_bar(d, 2, 59, 61, 61, netd_pct)
        self._draw_bar(d, 66, 59, 125, 61, netu_pct)
        return self._encode_1bpp(im)

    def render_pomo(self, state: dict) -> bytes:
        im, d = self._new_canvas()
        pomo_str = state.get("pomo_str", "30:00")
        pomo_state = state.get("pomo_state", "idle")
        pomo_phase = state.get("pomo_phase", "focus")
        focus_m = int(state.get("pomo_focus_mins", 30))
        break_m = int(state.get("pomo_break_mins", 10))
        rem = max(0, int(state.get("pomo_remaining", focus_m * 60)))
        tot = max(1, int(state.get("pomo_total", focus_m * 60)))

        if pomo_state == "paused":
            badge = "PAUSE"
        elif pomo_state == "running":
            badge = "BREAK" if pomo_phase == "break" else "FOCUS"
        else:
            badge = "READY"

        bw = max(38, px_text_width(badge, scale=1) + 8)
        d.rectangle((2, 2, 2 + bw, 12), fill=1)
        draw_px_text(d, 6, 4, badge, scale=1, fill=0)

        ratio_txt = f"{focus_m}M/{break_m}M"
        rw = px_text_width(ratio_txt, scale=1)
        draw_px_text(d, 126 - rw, 4, ratio_txt, scale=1, fill=1)

        draw_block_time(d, 16, 19, pomo_str, w=18, h=28, t=4, gap=3, fill=1)

        pct = max(0.0, min(1.0, (tot - rem) / tot))
        d.rectangle((4, 53, 123, 60), outline=1, fill=0)
        max_fill_x = 6 + int(round(115 * pct))
        for bx in range(6, max_fill_x, 5):
            bx_end = min(121, bx + 3)
            if bx_end >= bx:
                d.rectangle((bx, 55, bx_end, 58), fill=1)
        return self._encode_1bpp(im)

    def _pick_next_pet_state(self, pomo_state: str, pomo_phase: str) -> str:
        pool = ["walk", "dash", "jump", "wave", "peek", "sit"]
        if pomo_state == "running":
            if pomo_phase == "break":
                pool.extend(["coffee", "coffee"])
            else:
                pool.extend(["coding", "coding"])
        else:
            pool.extend(["coding", "coffee"])
        choices = [s for s in pool if s != self._pet_state]
        return random.choice(choices) if choices else "walk"

    def render_pet(self, state: dict) -> bytes:
        im, d = self._new_canvas()
        now = time.monotonic()
        dt = min(0.5, max(0.01, now - self._pet_last_tick))
        self._pet_last_tick = now

        user_idle_sec = float(state.get("user_idle_sec", 0.0))
        audio_playing = bool(state.get("audio_playing", False))
        pomo_state = state.get("pomo_state", "idle")
        pomo_phase = state.get("pomo_phase", "focus")
        just_active = user_idle_sec < 1.5

        # 环境状态优先覆盖，否则在多种有趣待机动作间平滑轮换
        if user_idle_sec > 90.0:
            mode = "sleep"
        elif user_idle_sec > 45.0:
            mode = "drowsy"
        elif audio_playing:
            mode = "dance"
        else:
            if now >= self._pet_state_until:
                self._pet_state = self._pick_next_pet_state(pomo_state, pomo_phase)
                dur_map = {
                    "walk": (4.5, 7.0),
                    "dash": (2.2, 3.6),
                    "jump": (2.6, 3.8),
                    "wave": (2.8, 4.0),
                    "peek": (3.0, 4.5),
                    "sit": (3.5, 5.2),
                    "coding": (4.5, 6.5),
                    "coffee": (4.2, 6.0),
                }
                lo, hi = dur_map.get(self._pet_state, (3.5, 5.5))
                self._pet_state_until = now + random.uniform(lo, hi)
            mode = self._pet_state

        hop_y = 0
        leg_phase = 0
        wave_dir = 0
        look_off = 1 if self._pet_dir > 0 else -1
        eye_style = "normal"
        squish = 0
        blink = (int(now * 10) % 39) in (0, 1)

        if mode == "sleep":
            eye_style = "sleep"
            squish = 1 if int(now * 1.4) % 2 == 0 else 0
            look_off = 0
            blink = False
        elif mode == "drowsy":
            # 犯困慢走并频繁眨眼/眯眼
            speed = 5.5
            self._pet_x += self._pet_dir * speed * dt
            if self._pet_x >= 78.0:
                self._pet_x, self._pet_dir = 78.0, -1
            elif self._pet_x <= 10.0:
                self._pet_x, self._pet_dir = 10.0, 1
            tick = int(now * 3)
            leg_phase = (tick % 2) + 1
            blink = (int(now * 2) % 5) < 3
            look_off = 0
        elif mode == "dance":
            # 听歌律动：居中附近小幅左右踩点 + 双手轮流高举 + 弯弯笑眼
            target_center = max(24.0, min(64.0, self._pet_x))
            self._pet_x += (target_center - self._pet_x) * min(1.0, dt * 3.0)
            beat = int(now * 4.2)
            hop_y = -2 if (beat % 2 == 0) else 0
            leg_phase = (beat % 2) + 1
            wave_cycle = (2, -1, 1, 2, 1, -1)
            wave_dir = wave_cycle[beat % len(wave_cycle)]
            eye_style = "happy"
            look_off = (-1, 0, 1, 0)[beat % 4]
            blink = False
        elif mode in ("walk", "dash"):
            speed = 26.0 if mode == "dash" else (17.0 if just_active else 12.5)
            self._pet_x += self._pet_dir * speed * dt
            if self._pet_x >= 80.0:
                self._pet_x = 80.0
                self._pet_dir = -1
            elif self._pet_x <= 8.0:
                self._pet_x = 8.0
                self._pet_dir = 1
            rate = 10 if mode == "dash" else 6
            tick = int(now * rate)
            leg_phase = (tick % 2) + 1
            hop_y = -1 if (tick % 2 == 1) else 0
            if mode == "dash":
                eye_style = "wide"
        elif mode == "jump":
            cyc = (now * 2.2) % 1.0
            if cyc < 0.2:
                squish = 1
                hop_y = 0
            else:
                arc = math.sin(((cyc - 0.2) / 0.8) * math.pi)
                hop_y = -int(round(7.0 * arc))
                wave_dir = 2
                eye_style = "happy"
                blink = False
            look_off = 0
        elif mode == "wave":
            tick = int(now * 4)
            wave_dir = 1 if (tick % 2 == 0) else -1
            eye_style = "happy"
            look_off = 0
            blink = False
        elif mode == "peek":
            phase = int(now * 2.5) % 4
            look_off = (-2, 0, 2, 0)[phase]
            eye_style = "wide" if phase == 2 else "normal"
        elif mode == "sit":
            squish = 1
            eye_style = "happy" if (int(now * 2) % 4 != 0) else "blink"
            look_off = 0
            blink = False
        elif mode == "coding":
            self._pet_x = max(10.0, min(62.0, self._pet_x))
            tick = int(now * 8)
            wave_dir = -1 if (tick % 3 == 0) else (1 if tick % 3 == 1 else 0)
            hop_y = -1 if (tick % 6 == 0) else 0
            eye_style = "focus"
            look_off = 1
            blink = False
        elif mode == "coffee":
            self._pet_x = max(10.0, min(64.0, self._pet_x))
            eye_style = "happy"
            squish = 1 if (int(now * 1.6) % 4 == 0) else 0
            look_off = 1
            blink = False

        # 绘制地面基线 & Clawd 本体
        d.line((0, 56, 127, 56), fill=1)
        cx = int(round(self._pet_x))
        cy = 31 + hop_y
        draw_official_clawd(
            d,
            cx,
            cy,
            w=40,
            h=25,
            fill=1,
            blink=blink,
            leg_phase=leg_phase,
            wave_dir=wave_dir,
            look_offset=look_off,
            eye_style=eye_style,
            squish=squish,
        )

        # 状态专属像素小道具与气泡动画（纯净点阵视觉，无多余文字）
        if mode == "sleep":
            z_off = int(now * 2.2) % 6
            draw_px_text(d, min(118, cx + 42), 25 - z_off, "z", scale=1, fill=1)
            if z_off >= 3:
                draw_px_text(d, min(120, cx + 48), 16 - (z_off - 3), "Z", scale=1, fill=1)
        elif mode == "drowsy":
            if int(now * 2) % 2 == 0:
                draw_px_text(d, min(118, cx + 42), 24, "~", scale=1, fill=1)
        elif mode == "dance":
            n_phase = int(now * 3) % 4
            lx = max(2, cx - 10)
            rx = min(120, cx + 44)
            draw_sprite(d, lx, 16 + (n_phase % 2) * 3, NOTE_ICON, scale=1, fill=1)
            draw_sprite(d, rx, 19 - (n_phase % 2) * 3, NOTE_ICON, scale=1, fill=1)
        elif mode in ("walk", "dash"):
            trail_x = (cx - 6) if self._pet_dir > 0 else (cx + 44)
            if 2 <= trail_x <= 125:
                d.point((trail_x, 54), fill=1)
                d.point((trail_x + (3 if self._pet_dir < 0 else -3), 53), fill=1)
                if mode == "dash":
                    d.line((trail_x, 47, trail_x + (-5 if self._pet_dir > 0 else 5), 47), fill=1)
                    d.line((trail_x, 50, trail_x + (-4 if self._pet_dir > 0 else 4), 50), fill=1)
        elif mode == "jump":
            if hop_y <= -3:
                if cx - 8 >= 2:
                    draw_sprite(d, cx - 8, 22, SPARKLE_ICON, scale=1, fill=1)
                if cx + 43 <= 121:
                    draw_sprite(d, cx + 43, 20, SPARKLE_ICON, scale=1, fill=1)
        elif mode in ("wave", "sit"):
            rise = int(now * 3) % 5
            hx = min(118, cx + 42)
            draw_sprite(d, hx, 24 - rise, HEART_ICON, scale=1, fill=1)
        elif mode == "peek":
            mark = "?" if (int(now * 2.5) % 4 < 2) else "!"
            draw_px_text(d, min(118, cx + 42), 20, mark, scale=1, fill=1)
        elif mode == "coding":
            px = min(106, cx + 45)
            draw_sprite(d, px, 44, MINI_PC_ICON, scale=2, fill=1)
            if int(now * 4) % 2 == 0:
                draw_sprite(d, px + 6, 33, SPARKLE_ICON, scale=1, fill=1)
        elif mode == "coffee":
            mx = min(110, cx + 45)
            draw_sprite(d, mx, 46, COFFEE_ICON, scale=2, fill=1)
            s_off = int(now * 3) % 3
            d.point((mx + 3, 43 - s_off), fill=1)
            d.point((mx + 7, 42 - ((s_off + 1) % 3)), fill=1)

        return self._encode_1bpp(im)

    def render_audio(self, state: dict) -> bytes:
        im, d = self._new_canvas()
        title = state.get("audio_title", "NO AUDIO PLAYING") or "NO AUDIO PLAYING"
        bands = state.get("audio_bands") or [0.0] * 20
        peaks = state.get("audio_peaks") or [0.0] * 20

        now = time.monotonic()
        if title != self._audio_last_title:
            self._audio_last_title = title
            self._audio_title_since = now
        elapsed = max(0.0, now - self._audio_title_since)
        scroll_px = 0 if elapsed < 1.5 else int((elapsed - 1.5) * 7.0)

        draw_mixed_text_scrolled(im, 2, 0, title, scroll_px=scroll_px, fill=1)

        total_cells = 15
        for i in range(min(20, len(bands))):
            bx = 4 + i * 6
            val = max(0.0, min(1.0, float(bands[i])))
            lit = max(1, min(total_cells, int(round(val * total_cells))))
            for k in range(lit):
                y1 = 60 - k * 3
                y0 = y1 - 1
                d.rectangle((bx, y0, bx + 3, y1), fill=1)

            pk = max(0.0, min(1.0, float(peaks[i])))
            pk_cell = max(1, min(total_cells, int(round(pk * total_cells))))
            if pk_cell > lit:
                cap_y = max(15, 60 - pk_cell * 3 + 1)
                d.line((bx, cap_y, bx + 3, cap_y), fill=1)

        return self._encode_1bpp(im)

    def _draw_ai_quota_block(
        self,
        d: ImageDraw.ImageDraw,
        y_top: int,
        badge: str,
        connected: bool,
        pct_5h: int,
        reset_5h: str,
        pct_wk: int,
        reset_wk: str,
    ):
        d.rectangle((2, y_top, 24, y_top + 9), fill=1)
        draw_px_text(d, 4, y_top + 1, badge, scale=1, fill=0)

        if connected:
            draw_px_text(d, 28, y_top + 1, f"5H {pct_5h:>2}%", scale=1, fill=1)
            draw_px_text(d, 125 - px_text_width(reset_5h), y_top + 1, reset_5h, scale=1, fill=1)
            self._draw_bar(d, 28, y_top + 10, 124, y_top + 13, pct_5h)

            draw_px_text(d, 28, y_top + 16, f"WK {pct_wk:>2}%", scale=1, fill=1)
            draw_px_text(d, 125 - px_text_width(reset_wk), y_top + 16, reset_wk, scale=1, fill=1)
            self._draw_bar(d, 28, y_top + 25, 124, min(63, y_top + 28), pct_wk)
        else:
            draw_px_text(d, 28, y_top + 1, "5H --%", scale=1, fill=1)
            off_lbl = "OFFLINE"
            draw_px_text(d, 125 - px_text_width(off_lbl), y_top + 1, off_lbl, scale=1, fill=1)
            self._draw_bar(d, 28, y_top + 10, 124, y_top + 13, 0)

            draw_px_text(d, 28, y_top + 16, "WK --%", scale=1, fill=1)
            draw_px_text(d, 125 - px_text_width("--"), y_top + 16, "--", scale=1, fill=1)
            self._draw_bar(d, 28, y_top + 25, 124, min(63, y_top + 28), 0)

    def render_ai(self, state: dict) -> bytes:
        im, d = self._new_canvas()
        q = state.get("ai", {})

        self._draw_ai_quota_block(
            d,
            y_top=2,
            badge="OAI",
            connected=bool(q.get("oai_connected", False)),
            pct_5h=int(q.get("oai_5h_pct", 0)),
            reset_5h=str(q.get("oai_5h_reset", "--:--")),
            pct_wk=int(q.get("oai_wk_pct", 0)),
            reset_wk=str(q.get("oai_wk_reset", "--")),
        )
        d.line((0, 33, 127, 33), fill=1)
        self._draw_ai_quota_block(
            d,
            y_top=36,
            badge="GGL",
            connected=bool(q.get("ggl_connected", False)),
            pct_5h=int(q.get("ggl_5h_pct", 0)),
            reset_5h=str(q.get("ggl_5h_reset", "--:--")),
            pct_wk=int(q.get("ggl_wk_pct", 0)),
            reset_wk=str(q.get("ggl_wk_reset", "--")),
        )

        return self._encode_1bpp(im)

    def render_weather(self, state: dict) -> bytes:
        """西安长安区实时天气与未来 3 天预报。"""
        im, d = self._new_canvas()
        fc = state.get("weather_forecast") or {}
        tc = fc.get("temp_c", state.get("weather_temp_c"))
        icon = fc.get("icon", state.get("weather_icon", "cloud_sun"))
        cond = str(fc.get("cond", "CLOUDY"))[:8]
        hum = fc.get("humidity")
        daily = fc.get("daily") or []

        # 顶栏：大图标 + 实时温度 + 地点/湿度
        draw_sprite(d, 3, 4, WEATHER_SPRITES.get(icon, WEATHER_SPRITES["cloud_sun"]), scale=2, fill=1)
        temp_str = f"{tc}°" if tc is not None else "--°"
        draw_px_text(d, 27, 3, temp_str, scale=2, fill=1)

        loc = "CHANGAN"
        draw_px_text(d, 126 - px_text_width(loc), 2, loc, scale=1, fill=1)
        sub_r = f"{cond} {hum}%" if hum is not None else cond
        draw_px_text(d, 126 - px_text_width(sub_r), 12, sub_r, scale=1, fill=1)

        d.line((0, 23, 127, 23), fill=1)

        # 底栏：3 列未来预报（TDY / TOM / D+2）
        col_centers = (21, 64, 106)
        if not daily:
            daily = [
                {"day": "TDY", "icon": icon, "lo": "--", "hi": "--"},
                {"day": "TOM", "icon": icon, "lo": "--", "hi": "--"},
                {"day": "D+2", "icon": icon, "lo": "--", "hi": "--"},
            ]
        for idx in range(min(3, len(daily))):
            cx = col_centers[idx]
            item = daily[idx]
            dlbl = str(item.get("day", "DAY"))[:3]
            lw = px_text_width(dlbl)
            draw_px_text(d, cx - lw // 2, 26, dlbl, scale=1, fill=1)

            sp = WEATHER_SPRITES.get(item.get("icon", "cloud_sun"), WEATHER_SPRITES["cloud_sun"])
            draw_sprite(d, cx - 10, 36, sp, scale=2, fill=1)

            rng = f"{item.get('lo', '--')}/{item.get('hi', '--')}°"
            rw = px_text_width(rng)
            draw_px_text(d, max(1, cx - rw // 2), 54, rng, scale=1, fill=1)

            if idx < 2:
                sep_x = (col_centers[idx] + col_centers[idx + 1]) // 2
                for sy in range(26, 62, 3):
                    d.point((sep_x, sy), fill=1)

        return self._encode_1bpp(im)

    # ---------------- 全屏提醒与系统状态特殊页 ----------------

    def render_alert(
        self,
        kind: str,
        message: str,
        flash_invert: bool = False,
        ai_provider: str = "",
        ai_state: str = "",
        ai_brand: str = "",
    ) -> bytes:
        """全屏提醒页：支持定时器铃铛页，以及按 AI 品牌 Logo 与四态语义定制的专属提醒卡片。"""
        return render_alert_frame(
            kind=kind,
            message=message,
            flash_invert=flash_invert,
            ai_provider=ai_provider,
            ai_state=ai_state,
            ai_brand=ai_brand,
            helpers=self._extra_helpers,
        )

    def render_locked(self) -> bytes:
        im, d = self._new_canvas()
        draw_sprite(d, 56, 9, LOCK_ICON, scale=2, fill=1)
        draw_block_time(d, 28, 32, datetime.now().strftime("%H:%M"), w=13, h=22, t=3, gap=3, fill=1)
        return self._encode_1bpp(im)

    def _render_crt_aperture_text(self, title: str, sub: str, aperture: float, bar_span: float) -> bytes:
        """
        互为镜像对称的纯文字 CRT 光圈开合过渡动画：
          - 解锁时由中央亮点横向拉伸成光束，上下双轨对称拉开展示 WELCOME / DESK ONLINE
          - 锁屏时对称收拢夹闭 GOODBYE / DESK OFFLINE，退化为光束后缩回原点熄灭
        """
        im, d = self._new_canvas()
        ap = max(0.0, min(1.0, aperture))
        sp = max(0.0, min(1.0, bar_span))

        if ap <= 0.01:
            half_w = int(round(60.0 * sp))
            if half_w <= 1:
                d.rectangle((63, 31, 64, 32), fill=1)
            else:
                d.line((64 - half_w, 31, 63 + half_w, 31), fill=1)
                d.line((64 - half_w, 32, 63 + half_w, 32), fill=1)
            return self._encode_1bpp(im)

        half_h = max(1, int(round(20.0 * ap)))
        y_top = 31 - half_h
        y_bot = 32 + half_h

        tw = px_text_width(title, scale=2)
        draw_px_text(d, (LCD_WIDTH - tw) // 2, 17, title, scale=2, fill=1)
        sw = px_text_width(sub, scale=1)
        draw_px_text(d, (LCD_WIDTH - sw) // 2, 39, sub, scale=1, fill=1)

        # 上下双轨对开遮罩，仅保留光圈窗口内的文字
        if y_top > 0:
            d.rectangle((0, 0, LCD_WIDTH - 1, y_top - 1), fill=0)
        if y_bot < LCD_HEIGHT - 1:
            d.rectangle((0, y_bot + 1, LCD_WIDTH - 1, LCD_HEIGHT - 1), fill=0)

        x0 = 64 - int(round(60.0 * sp))
        x1 = 63 + int(round(60.0 * sp))
        d.line((x0, y_top, x1, y_top), fill=1)
        d.line((x0, y_bot, x1, y_bot), fill=1)
        if ap > 0.85:
            d.line((x0, y_top, x0, y_top + 2), fill=1)
            d.line((x1, y_top, x1, y_top + 2), fill=1)
            d.line((x0, y_bot - 2, x0, y_bot), fill=1)
            d.line((x1, y_bot - 2, x1, y_bot), fill=1)

        return self._encode_1bpp(im)

    def render_welcome(self, progress: float) -> bytes:
        """约 2.5s 解锁欢迎动画：中央光标拉线 -> 上下双轨对称揭开纯文字 WELCOME / DESK ONLINE。"""
        p = max(0.0, min(1.0, progress))
        if p < 0.22:
            t = p / 0.22
            span = 1.0 - (1.0 - t) ** 2
            return self._render_crt_aperture_text("WELCOME", "DESK ONLINE", aperture=0.0, bar_span=span)
        if p < 0.62:
            t = (p - 0.22) / 0.40
            ap = 1.0 - (1.0 - t) ** 3
            return self._render_crt_aperture_text("WELCOME", "DESK ONLINE", aperture=ap, bar_span=1.0)
        return self._render_crt_aperture_text("WELCOME", "DESK ONLINE", aperture=1.0, bar_span=1.0)

    def render_goodbye(self, progress: float) -> bytes:
        """约 2.0s 锁屏再见动画：GOODBYE / DESK OFFLINE 上下双轨对称闭合 -> 横线收束为原点。"""
        p = max(0.0, min(1.0, progress))
        if p < 0.35:
            return self._render_crt_aperture_text("GOODBYE", "DESK OFFLINE", aperture=1.0, bar_span=1.0)
        if p < 0.78:
            t = (p - 0.35) / 0.43
            ap = 1.0 - (t ** 3)
            return self._render_crt_aperture_text("GOODBYE", "DESK OFFLINE", aperture=ap, bar_span=1.0)
        t = (p - 0.78) / 0.22
        span = (1.0 - t) ** 2
        return self._render_crt_aperture_text("GOODBYE", "DESK OFFLINE", aperture=0.0, bar_span=span)
