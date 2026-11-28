import json
import math
import os
import random
import re
import threading
import time
from datetime import datetime
from PIL import Image, ImageDraw, ImageFont

LCD_WIDTH = 128
LCD_HEIGHT = 64

# 4x4 有序 Bayer 抖动矩阵（用于在 1-bit 单色屏上表现细腻明暗与光晕过渡）
BAYER4 = (
    (0, 8, 2, 10),
    (12, 4, 14, 6),
    (3, 11, 1, 9),
    (15, 7, 13, 5),
)

# (mode_key, display_cn, group_title)
# 严格对应：上次推荐 4 类共 10 个 + 本次推荐 3 类共 12 个 = 22 个扩展页面
EXTRA_SCENES: list[tuple[str, str, str]] = [
    # 上次推荐 4 类 (10)
    ("wireframe_3d", "3D 线框", "科幻几何 & Demoscene"),
    ("lissajous", "李萨如曲线", "科幻几何 & Demoscene"),
    ("starfield", "曲速星海", "科幻几何 & Demoscene"),
    ("radar", "雷达扫描", "机甲 / 雷达 / 核心"),
    ("reactor", "反应堆核心", "机甲 / 雷达 / 核心"),
    ("matrix", "数字雨时钟", "自动演化 & 数字雨"),
    ("life", "生命游戏", "自动演化 & 数字雨"),
    ("ripple", "水滴涟漪", "自动演化 & 数字雨"),
    ("arcade", "自动街机", "自动街机 & 窗景"),
    ("cozy", "壁炉雪景", "自动街机 & 窗景"),
    # 本次推荐 3 类 (12)
    ("joy_division", "脉冲山脉", "经典屏保 & 复古 UI"),
    ("maze_3d", "3D 迷宫漫游", "经典屏保 & 复古 UI"),
    ("vu_meter", "模拟 VU 表", "经典屏保 & 复古 UI"),
    ("dvd_bounce", "撞角弹跳", "经典屏保 & 复古 UI"),
    ("maze_solver", "迷宫寻路", "算法 & 机械美学"),
    ("gears", "机械齿轮", "算法 & 机械美学"),
    ("ecg", "心跳监护", "算法 & 机械美学"),
    ("lorenz", "洛伦兹蝴蝶", "算法 & 机械美学"),
    ("aquarium", "像素鱼缸", "微缩生态 & 窗景"),
    ("train", "夜行列车", "微缩生态 & 窗景"),
    ("black_hole", "黑洞吸积盘", "微缩生态 & 窗景"),
    ("hex_term", "黑客终端", "微缩生态 & 窗景"),
    # 新增：音乐可视化专属合集 (6)
    ("mirror_eq", "镜像声浪", "音乐律动 & 播放器"),
    ("radar_spec", "环形声波", "音乐律动 & 播放器"),
    ("vinyl_deck", "黑胶唱片", "音乐律动 & 播放器"),
    ("cassette", "复古磁带", "音乐律动 & 播放器"),
    ("spectrum_3d", "3D 瀑布流", "音乐律动 & 播放器"),
    ("matrix_eq", "律动方块墙", "音乐律动 & 播放器"),
    # 新增：金融行情 & 市场 (6)
    ("mkt_indices", "全球指数", "金融行情 & 市场"),
    ("stock_list", "重点企业", "金融行情 & 市场"),
    ("stock_focus", "分时焦点", "金融行情 & 市场"),
    ("kline_chart", "专业 K 线", "金融行情 & 市场"),
    ("macro_assets", "汇率黄金", "金融行情 & 市场"),
    ("ticker_tape", "行情跑马灯", "金融行情 & 市场"),
    # 新增：英语六级学习 & 记忆 (6)
    ("vocab_card", "六级单词卡", "英语学习 & 记忆"),
    ("vocab_brief", "六级三词记", "英语学习 & 记忆"),
    ("spelling_quiz", "六级拼写测", "英语学习 & 记忆"),
    ("collocation", "六级词组卡", "英语学习 & 记忆"),
    ("confusable_pair", "六级易混辨", "英语学习 & 记忆"),
    ("root_affix", "六级词根记", "英语学习 & 记忆"),
]

EXTRA_MODE_KEYS = tuple(k for k, _, _ in EXTRA_SCENES)
AUDIO_EXTRA_KEYS = (
    "vu_meter",
    "joy_division",
    "mirror_eq",
    "radar_spec",
    "vinyl_deck",
    "cassette",
    "spectrum_3d",
    "matrix_eq",
)
FINANCE_EXTRA_KEYS = (
    "mkt_indices",
    "stock_list",
    "stock_focus",
    "kline_chart",
    "macro_assets",
    "ticker_tape",
)

# 经典 Chrome 小恐龙（高识别度 12x13 像素轮廓）
DINO_A = [
    "000000111110",
    "000001101111",
    "000001111111",
    "000001111000",
    "000001111110",
    "100011110000",
    "100111111000",
    "111111110000",
    "011111100000",
    "001111000000",
    "001101000000",
    "001001100000",
    "001100000000",
]

DINO_B = [
    "000000111110",
    "000001101111",
    "000001111111",
    "000001111000",
    "000001111110",
    "100011110000",
    "100111111000",
    "111111110000",
    "011111100000",
    "001111000000",
    "001001100000",
    "001100100000",
    "000000110000",
]

CACTUS_SPR = [
    "001100",
    "101100",
    "101101",
    "111101",
    "001111",
    "001100",
    "001100",
    "001100",
]

CLOUD_SPR = [
    "000111100000",
    "011111111000",
    "111111111110",
    "011111111100",
]

ANGELFISH_R = [
    "000011100000",
    "000111110000",
    "101110111100",
    "111111110110",
    "111110111111",
    "101111111100",
    "000111110000",
    "000011100000",
]

ANGELFISH_L = [row[::-1] for row in ANGELFISH_R]

TINYFISH_R = [
    "00111100",
    "10110110",
    "11111111",
    "10111110",
    "00111100",
]

TINYFISH_L = [row[::-1] for row in TINYFISH_R]

HEART_MINI = [
    "0110110",
    "1111111",
    "1111111",
    "0111110",
    "0011100",
    "0001000",
]


def _load_extra_cjk_font():
    for path in (r"C:\Windows\Fonts\simsun.ttc", r"C:\Windows\Fonts\mingliub.ttc"):
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, 12)
            except Exception:
                pass
    return ImageFont.load_default()


_EXTRA_CJK_12 = _load_extra_cjk_font()


def _dither_on(x: int, y: int, level: float) -> bool:
    """Bayer 4x4 有序抖动：level in [0.0, 1.0]。"""
    if level <= 0.0:
        return False
    if level >= 1.0:
        return True
    return level * 16.0 > BAYER4[y & 3][x & 3]


class ExtraSceneRenderer:
    """22 个高精致度 128x64 单色点阵屏装饰页面渲染引擎。"""

    def __init__(self, helpers: dict):
        self._h = helpers
        now = time.monotonic()

        # 3. Starfield
        self._stars = [
            [random.uniform(-1.0, 1.0), random.uniform(-0.55, 0.55), random.uniform(0.12, 1.0)]
            for _ in range(72)
        ]

        # 4. Radar
        self._blips = [[0.65, 16, now - 0.5], [2.15, 22, now - 1.2], [3.85, 13, now - 1.8], [5.15, 23, now - 0.2]]

        # 6. Matrix rain
        self._drops = [
            {"y": random.randint(-30, 62), "len": random.randint(6, 13), "spd": random.uniform(18.0, 34.0)}
            for _ in range(25)
        ]
        self._matrix_tick = now

        # 7. Game of Life (40x19 LED 矩阵格，3px 间距 + 2x2 发光点)
        self._life_w = 40
        self._life_h = 19
        self._life_grid = self._make_life_seed()
        self._life_last_step = now
        self._life_hashes: list[int] = []

        # 8. Rain Ripple (预置多层错开涟漪 + 落雨)
        self._ripples: list[dict] = [
            {"x": 38, "y": 32, "t": now - 0.85, "max_r": 28},
            {"x": 86, "y": 24, "t": now - 0.35, "max_r": 26},
            {"x": 64, "y": 44, "t": now - 1.25, "max_r": 32},
            {"x": 102, "y": 40, "t": now - 0.60, "max_r": 24},
        ]
        self._next_ripple = now + 0.35
        self._falling_drops = [[random.randint(12, 116), random.uniform(2, 26), random.uniform(32, 48)] for _ in range(5)]
        self._ripple_tick = now

        # 9. AI Arcade (Dino)
        self._dino_y = 0.0
        self._dino_vy = 0.0
        self._dino_obs: list[float] = [96.0, 158.0]
        self._dino_score = 42
        self._dino_hi = 380
        self._dino_tick = now

        # 10. Cozy fireplace & snowy window
        self._flakes = [[random.uniform(71, 120), random.uniform(8, 52), random.uniform(7, 13)] for _ in range(18)]
        self._embers = [[random.uniform(22, 42), random.uniform(24, 46), random.uniform(9, 17)] for _ in range(9)]
        self._cozy_tick = now

        # 12. 3D Raycasting Maze
        self._map3d = [
            "11111111111",
            "10001000001",
            "10101011101",
            "10100010001",
            "10111010111",
            "10001000101",
            "11101110101",
            "10000010001",
            "10111011101",
            "10001000001",
            "11111111111",
        ]
        self._cam3d_x = 1.5
        self._cam3d_y = 1.5
        self._cam3d_ang = 0.0
        self._cam3d_dir_idx = 0
        self._cam3d_tick = now

        # 13. Analog VU Meter
        self._vu_l = 0.35
        self._vu_r = 0.28

        # 14. DVD Bounce
        self._dvd_x = 20.0
        self._dvd_y = 18.0
        self._dvd_vx = 34.0
        self._dvd_vy = 22.0
        self._dvd_trail: list[tuple[int, int]] = []
        self._dvd_corners = 0
        self._dvd_celebrate_until = 0.0
        self._dvd_tick = now

        # 15. Maze Builder + Solver (29x13, 1px 精致细墙)
        self._ms_w = 29
        self._ms_h = 13
        self._ms_reset()

        # 17. ECG (预渲染完整波形让首屏即饱满)
        self._ecg_buf = [42] * LCD_WIDTH
        self._ecg_x = 0
        self._ecg_phase = 0.0
        self._ecg_tick = now
        self._ecg_flash_until = 0.0
        for _ in range(105):
            self._advance_ecg_sample(72)

        # 18. Lorenz (预积分 640 点呈现饱满双翼蝴蝶)
        self._lx, self._ly, self._lz = 0.1, 0.0, 0.0
        self._lorenz_pts: list[tuple[float, float, float]] = []
        for _ in range(640):
            self._step_lorenz(0.008)

        # 19. Aquarium
        self._fish = [
            {"x": 24.0, "y": 21.0, "dir": 1, "spd": 12.0, "big": True},
            {"x": 86.0, "y": 33.0, "dir": -1, "spd": 9.5, "big": True},
            {"x": 52.0, "y": 14.0, "dir": 1, "spd": 16.0, "big": False},
        ]
        self._bubbles = [[random.uniform(14, 114), random.uniform(10, 52), random.random() > 0.5] for _ in range(10)]
        self._aqua_crab_x = 52.0
        self._aqua_crab_dir = 1
        self._aqua_tick = now

        # 21. Black hole accretion dust
        self._dust = [
            [random.uniform(0, 2 * math.pi), random.uniform(14.0, 50.0), random.uniform(0.8, 1.5)]
            for _ in range(48)
        ]
        self._bh_tick = now

        # 22. Hex Terminal (预填满屏日志，切入即完整呈现)
        self._hex_pool = [
            "7F2A DMA_CH0 SYNC",
            "801C FFT_4096 PASS",
            "8400 CRC32 OK",
            "91B2 CDC_921K TX",
            "A04E SHM_LIVE ON",
            "B390 OAI_SYNC OK",
            "C201 TLS_V13 OK",
            "D8FF PWM_RAMP 85",
        ]
        self._hex_lines: list[str] = list(self._hex_pool[:4])
        self._hex_last = now

        # 23~28. 新增音乐可视化共享状态
        self._aud_tick = now
        self._aud_last_title = ""
        self._aud_title_since = now
        self._aud_bands = [0.0] * 20
        self._aud_peaks = [0.0] * 20
        self._aud_beat = 0.0
        self._aud_prev_bass = 0.0
        self._aud_spin = 0.0
        self._arm_pos = 0.0
        self._wf_hist: list[list[float]] = [[0.0] * 20 for _ in range(9)]
        self._wf_last_push = now
        self._meq_caps = [0.0] * 16
        self._meq_cap_tick = now

        # 35~40. 六级英语动态词库状态（每日轮换洗牌 + 外置 JSON 热载 + 周期联网同步）
        self._cet6_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cet6_vocab.json")
        self._cet6_mtime = 0.0
        self._cet6_day_key = ""
        self._cet6_words: list[tuple[str, str, str]] = []
        self._cet6_brief_words: list[tuple[str, str, str]] = []
        self._cet6_phrases: list[tuple[str, str]] = []
        self._cet6_syncing = False
        self._load_cet6_bank(force=True)

    def render(self, mode: str, state: dict) -> bytes:
        fn = getattr(self, f"_render_{mode}", None)
        if fn is None:
            return b"\x00" * 1024
        return fn(state)

    @staticmethod
    def _canvas() -> tuple[Image.Image, ImageDraw.ImageDraw]:
        im = Image.new("1", (LCD_WIDTH, LCD_HEIGHT), 0)
        return im, ImageDraw.Draw(im)

    def _pill(self, d, x: int, y: int, text: str) -> int:
        tw = self._h["px_text_width"](text, scale=1)
        d.rectangle((x, y, x + tw + 5, y + 9), fill=1)
        self._h["draw_px_text"](d, x + 3, y + 1, text, scale=1, fill=0)
        return x + tw + 6

    @staticmethod
    def _hud_corners(d, m: int = 1, arm: int = 5):
        for sx, sy, dx, dy in (
            (m, m, arm, arm),
            (LCD_WIDTH - 1 - m, m, -arm, arm),
            (m, LCD_HEIGHT - 1 - m, arm, -arm),
            (LCD_WIDTH - 1 - m, LCD_HEIGHT - 1 - m, -arm, -arm),
        ):
            d.line((sx, sy, sx + dx, sy), fill=1)
            d.line((sx, sy, sx, sy + dy), fill=1)

    # ---------------- 1. 3D 线框（双层套体 + 发光节点 + 机甲角标） ----------------
    def _render_wireframe_3d(self, _state: dict) -> bytes:
        im, d = self._canvas()
        t = time.monotonic()
        ax, ay, az = t * 0.85, t * 1.25, t * 0.4

        def project(verts, scale, cx=64.0, cy=33.0, mul_a=1.0):
            ca, sa = math.cos(ax * mul_a), math.sin(ax * mul_a)
            cb, sb = math.cos(ay * mul_a), math.sin(ay * mul_a)
            cg, sg = math.cos(az * mul_a), math.sin(az * mul_a)
            out = []
            for x, y, z in verts:
                y1, z1 = y * ca - z * sa, y * sa + z * ca
                x2, z2 = x * cb + z1 * sb, -x * sb + z1 * cb
                x3, y3 = x2 * cg - y1 * sg, x2 * sg + y1 * cg
                f = scale / (3.6 + z2)
                out.append((int(round(cx + x3 * f)), int(round(cy + y3 * f))))
            return out

        cube = [(-1, -1, -1), (1, -1, -1), (1, 1, -1), (-1, 1, -1), (-1, -1, 1), (1, -1, 1), (1, 1, 1), (-1, 1, 1)]
        edges = [(0, 1), (1, 2), (2, 3), (3, 0), (4, 5), (5, 6), (6, 7), (7, 4), (0, 4), (1, 5), (2, 6), (3, 7)]
        pts = project(cube, 56.0)
        for u, v in edges:
            d.line((pts[u], pts[v]), fill=1)
        for px, py in pts:
            d.rectangle((px - 1, py - 1, px + 1, py + 1), fill=1)

        octa = [(0, 0, -0.82), (0.82, 0, 0), (0, 0.82, 0), (-0.82, 0, 0), (0, -0.82, 0), (0, 0, 0.82)]
        o_edges = [(0, 1), (0, 2), (0, 3), (0, 4), (5, 1), (5, 2), (5, 3), (5, 4), (1, 2), (2, 3), (3, 4), (4, 1)]
        opts = project(octa, 46.0, mul_a=-1.1)
        for u, v in o_edges:
            d.line((opts[u], opts[v]), fill=1)

        self._hud_corners(d, m=2, arm=6)
        self._pill(d, 6, 4, "CUBE")
        deg = int((t * 72) % 360)
        rt = f"YAW {deg:03d}"
        self._h["draw_px_text"](d, 118 - self._h["px_text_width"](rt), 5, rt, scale=1, fill=1)
        return im.tobytes()

    # ---------------- 2. 李萨如曲线（平滑标尺 + 动点光珠） ----------------
    def _render_lissajous(self, _state: dict) -> bytes:
        im, d = self._canvas()
        t = time.monotonic()
        ratios = [(1, 2), (2, 3), (3, 4), (3, 5), (4, 5)]
        a, b = ratios[int(t // 8) % len(ratios)]
        delta = t * 1.35

        # 细微坐标轴刻度点
        for gx in range(18, 120, 6):
            d.point((gx, 32), fill=1)
        for gy in range(8, 58, 5):
            d.point((64, gy), fill=1)

        pts = []
        steps = 150
        for i in range(steps + 1):
            th = (i / steps) * 2.0 * math.pi
            px = int(round(68 + 50 * math.sin(a * th + delta)))
            py = int(round(32 + 25 * math.sin(b * th)))
            pts.append((px, py))
        d.line(pts, fill=1)

        # 曲线上奔跑的亮珠
        head_th = (t * 2.4) % (2.0 * math.pi)
        hx = int(round(68 + 50 * math.sin(a * head_th + delta)))
        hy = int(round(32 + 25 * math.sin(b * head_th)))
        d.ellipse((hx - 2, hy - 2, hx + 2, hy + 2), fill=1)

        self._pill(d, 2, 2, f"{a}:{b}")
        return im.tobytes()

    # ---------------- 3. 曲速星海（飞船舷窗 HUD + 多级星芒） ----------------
    def _render_starfield(self, _state: dict) -> bytes:
        im, d = self._canvas()
        t = time.monotonic()
        warp = 0.5 + 0.5 * math.sin(t * 0.7)
        speed = 0.025 + 0.022 * warp

        for s in self._stars:
            old_z = s[2]
            s[2] -= speed
            if s[2] <= 0.04:
                s[0] = random.uniform(-1.0, 1.0)
                s[1] = random.uniform(-0.55, 0.55)
                s[2] = 1.0
                continue
            px0 = int(round(64 + (s[0] / old_z) * 60))
            py0 = int(round(32 + (s[1] / old_z) * 34))
            px1 = int(round(64 + (s[0] / s[2]) * 60))
            py1 = int(round(32 + (s[1] / s[2]) * 34))
            if not (0 <= px1 < LCD_WIDTH and 0 <= py1 < LCD_HEIGHT):
                s[0] = random.uniform(-1.0, 1.0)
                s[1] = random.uniform(-0.55, 0.55)
                s[2] = 1.0
                continue
            d.line((px0, py0, px1, py1), fill=1)
            if s[2] < 0.35:
                d.rectangle((px1, py1, min(127, px1 + 1), min(63, py1 + 1)), fill=1)

        # 中心瞄准准星与舷窗边框角
        d.line((59, 32, 61, 32), fill=1)
        d.line((67, 32, 69, 32), fill=1)
        d.line((64, 27, 64, 29), fill=1)
        d.line((64, 35, 64, 37), fill=1)
        self._hud_corners(d, m=2, arm=6)
        return im.tobytes()

    # ---------------- 4. 雷达扫描（带 Bayer 荧光余辉扇区 + 目标锁定框） ----------------
    def _render_radar(self, _state: dict) -> bytes:
        im, d = self._canvas()
        px_buf = im.load()
        t = time.monotonic()
        cx, cy, r = 34, 32, 28
        ang = (t * 2.1) % (2.0 * math.pi)

        # 扫描扇区 Bayer 余辉（后曳 48° 渐变点阵余辉）
        wedge = 0.85
        for py in range(cy - r + 1, cy + r):
            dy = py - cy
            for px in range(cx - r + 1, cx + r):
                dx = px - cx
                dist2 = dx * dx + dy * dy
                if dist2 < r * r and dist2 > 4:
                    pa = math.atan2(dy, dx) % (2.0 * math.pi)
                    lag = (ang - pa) % (2.0 * math.pi)
                    if lag < wedge:
                        lvl = 0.55 * (1.0 - lag / wedge)
                        if _dither_on(px, py, lvl):
                            px_buf[px, py] = 1

        d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=1)
        d.ellipse((cx - 19, cy - 19, cx + 19, cy + 19), outline=1)
        d.ellipse((cx - 10, cy - 10, cx + 10, cy + 10), outline=1)
        d.line((cx - r, cy, cx + r, cy), fill=1)
        d.line((cx, cy - r, cx, cy + r), fill=1)
        d.line((cx, cy, cx + int(round(math.cos(ang) * r)), cy + int(round(math.sin(ang) * r))), fill=1)

        for blip in self._blips:
            ba, br, _ = blip
            diff = abs((ang - ba + math.pi) % (2.0 * math.pi) - math.pi)
            if diff < 0.16:
                blip[2] = t
            age = t - blip[2]
            if age < 2.4:
                bx = cx + int(round(math.cos(ba) * br))
                by = cy + int(round(math.sin(ba) * br))
                d.rectangle((bx - 1, by - 1, bx + 1, by + 1), fill=1)
                if age < 0.9:
                    d.rectangle((bx - 3, by - 3, bx + 3, by + 3), outline=1)

        self._pill(d, 71, 4, "RADAR")
        deg = int(math.degrees(ang)) % 360
        self._h["draw_px_text"](d, 71, 18, f"HDG {deg:03d}°", scale=1, fill=1)
        self._h["draw_px_text"](d, 71, 29, "TGT  04", scale=1, fill=1)
        d.rectangle((71, 41, 123, 58), outline=1)
        for i in range(6):
            bh = 3 + ((int(t * 5) + i * 3) % 12)
            d.rectangle((74 + i * 8, 56 - bh, 79 + i * 8, 56), fill=1)
        return im.tobytes()

    # ---------------- 5. 反应堆核心（逐像素精密圆弧 + Bayer 核心辉光） ----------------
    def _draw_smooth_arc(self, px_buf, cx: int, cy: int, rad: float, deg0: float, deg1: float, thick: int = 2):
        step = 1.5 / max(10.0, rad)
        a0, a1 = math.radians(deg0), math.radians(deg1)
        a = a0
        while a <= a1:
            ca, sa = math.cos(a), math.sin(a)
            for dr in range(thick):
                px = int(round(cx + ca * (rad - dr)))
                py = int(round(cy + sa * (rad - dr)))
                if 0 <= px < LCD_WIDTH and 0 <= py < LCD_HEIGHT:
                    px_buf[px, py] = 1
            a += step

    def _render_reactor(self, _state: dict) -> bytes:
        im, d = self._canvas()
        px_buf = im.load()
        t = time.monotonic()
        cx, cy = 64, 32

        # 外圈刻度环
        for k in range(24):
            a = k * (math.pi / 12.0)
            r0 = 28 if k % 3 == 0 else 29
            d.line((
                cx + int(round(math.cos(a) * r0)),
                cy + int(round(math.sin(a) * r0)),
                cx + int(round(math.cos(a) * 30)),
                cy + int(round(math.sin(a) * 30)),
            ), fill=1)

        base1 = (t * 52) % 360
        for k in range(4):
            s = base1 + k * 90
            self._draw_smooth_arc(px_buf, cx, cy, 24.5, s, s + 56, thick=2)

        base2 = (-t * 80) % 360
        for k in range(3):
            s = base2 + k * 120
            self._draw_smooth_arc(px_buf, cx, cy, 17.5, s, s + 78, thick=2)

        base3 = (t * 115) % 360
        for k in range(2):
            s = base3 + k * 180
            self._draw_smooth_arc(px_buf, cx, cy, 11.0, s, s + 115, thick=2)

        # 呼吸 Bayer 核心光晕
        pulse = 0.5 + 0.5 * math.sin(t * 4.5)
        core_r = 4 + int(round(2 * pulse))
        for py in range(cy - 8, cy + 9):
            for px in range(cx - 8, cx + 9):
                dist = math.hypot(px - cx, py - cy)
                if dist <= core_r:
                    px_buf[px, py] = 1
                elif dist <= core_r + 3 and _dither_on(px, py, 0.5):
                    px_buf[px, py] = 1

        # 左右科幻稳压支架
        d.line((12, 16, 20, 24), fill=1)
        d.line((12, 48, 20, 40), fill=1)
        d.line((12, 16, 12, 48), fill=1)
        d.line((115, 16, 107, 24), fill=1)
        d.line((115, 48, 107, 40), fill=1)
        d.line((115, 16, 115, 48), fill=1)
        self._hud_corners(d, m=2, arm=5)
        return im.tobytes()

    # ---------------- 6. 黑客帝国数字雨（拖尾光束 + 双线镂空牌） ----------------
    def _render_matrix(self, _state: dict) -> bytes:
        im, d = self._canvas()
        now = time.monotonic()
        dt = min(0.25, max(0.01, now - self._matrix_tick))
        self._matrix_tick = now

        for col_i, dr in enumerate(self._drops):
            dr["y"] += dr["spd"] * dt
            if dr["y"] - dr["len"] * 3 > LCD_HEIGHT:
                dr["y"] = random.uniform(-20, -3)
                dr["len"] = random.randint(6, 13)
                dr["spd"] = random.uniform(18.0, 34.0)
            cx = 2 + col_i * 5
            hy = int(dr["y"])
            for k in range(dr["len"]):
                py = hy - k * 3
                if 0 <= py < LCD_HEIGHT - 2:
                    if k == 0:
                        d.rectangle((cx, py, cx + 2, py + 2), fill=1)
                    elif k <= 3:
                        d.rectangle((cx + 1, py, cx + 1, py + 2), fill=1)
                    elif (k + int(now * 8) + col_i) % 2 == 0:
                        d.point((cx + 1, py), fill=1)

        # 中央精致双框悬浮时牌
        d.rectangle((21, 17, 106, 46), fill=0, outline=1)
        d.rectangle((23, 19, 104, 44), fill=0, outline=1)
        hm = datetime.now().strftime("%H:%M")
        self._h["draw_block_time"](d, 28, 22, hm, w=12, h=20, t=3, gap=3, fill=1)
        return im.tobytes()

    # ---------------- 7. 康威生命游戏（40x19 精密 LED 阵列） ----------------
    def _make_life_seed(self) -> list[list[int]]:
        w, h = 40, 19
        g = [[0] * w for _ in range(h)]
        # 多组 Methuselah + 飞船 + 饱满有机分布
        cx, cy = w // 2, h // 2
        for dx, dy in ((0, 1), (1, 0), (1, 1), (1, 2), (2, 0)):
            g[(cy + dy - 1) % h][(cx + dx - 1) % w] = 1
        for ox, oy in ((5, 4), (30, 4), (5, 13), (30, 13)):
            for dx, dy in ((1, 0), (2, 1), (0, 2), (1, 2), (2, 2)):
                g[(oy + dy) % h][(ox + dx) % w] = 1
        for y in range(2, h - 2):
            for x in range(3, w - 3):
                if random.random() < 0.24:
                    g[y][x] = 1
        return g

    def _render_life(self, _state: dict) -> bytes:
        im, d = self._canvas()
        now = time.monotonic()
        if now - self._life_last_step >= 0.11:
            self._life_last_step = now
            w, h, g = self._life_w, self._life_h, self._life_grid
            ng = [[0] * w for _ in range(h)]
            alive = 0
            for y in range(h):
                ym, yp = (y - 1) % h, (y + 1) % h
                for x in range(w):
                    xm, xp = (x - 1) % w, (x + 1) % w
                    cnt = (
                        g[ym][xm] + g[ym][x] + g[ym][xp]
                        + g[y][xm] + g[y][xp]
                        + g[yp][xm] + g[yp][x] + g[yp][xp]
                    )
                    val = 1 if (cnt == 3 or (g[y][x] and cnt == 2)) else 0
                    ng[y][x] = val
                    alive += val
            self._life_grid = ng
            hval = hash(tuple(tuple(r) for r in ng))
            if alive < 8 or hval in self._life_hashes:
                self._life_grid = self._make_life_seed()
                self._life_hashes.clear()
            else:
                self._life_hashes.append(hval)
                if len(self._life_hashes) > 6:
                    self._life_hashes.pop(0)

        d.rectangle((2, 2, 125, 61), outline=1)
        ox, oy = 4, 4
        for y in range(self._life_h):
            row = self._life_grid[y]
            for x in range(self._life_w):
                if row[x]:
                    px, py = ox + x * 3, oy + y * 3
                    d.rectangle((px, py, px + 1, py + 1), fill=1)
        return im.tobytes()

    # ---------------- 8. 水滴同心涟漪（落雨 + 多重干涉水波） ----------------
    def _render_ripple(self, _state: dict) -> bytes:
        im, d = self._canvas()
        now = time.monotonic()
        dt = min(0.2, max(0.01, now - self._ripple_tick))
        self._ripple_tick = now

        if now >= self._next_ripple:
            self._ripples.append({
                "x": random.randint(16, 112),
                "y": random.randint(14, 52),
                "t": now,
                "max_r": random.randint(24, 34),
            })
            self._next_ripple = now + random.uniform(0.32, 0.62)

        # 空中下落雨丝
        for dr in self._falling_drops:
            dr[1] += dr[2] * dt
            if dr[1] > 48:
                dr[0] = random.randint(12, 116)
                dr[1] = random.uniform(2, 12)
            d.line((int(dr[0]), int(dr[1]), int(dr[0]), int(dr[1] + 5)), fill=1)

        alive = []
        for rp in self._ripples:
            r = (now - rp["t"]) * 14.0
            if r <= rp["max_r"]:
                alive.append(rp)
                ir = int(round(r))
                rx, ry = rp["x"], rp["y"]
                if ir <= 1:
                    d.line((rx - 2, ry, rx + 2, ry), fill=1)
                    d.line((rx, ry - 2, rx, ry + 2), fill=1)
                else:
                    # 透视椭圆波纹（比正圆更有俯视水面空间感！）
                    ry_e = max(1, int(round(ir * 0.55)))
                    d.ellipse((rx - ir, ry - ry_e, rx + ir, ry + ry_e), outline=1)
                if ir >= 8:
                    r2 = ir - 6
                    ry2 = max(1, int(round(r2 * 0.55)))
                    d.ellipse((rx - r2, ry - ry2, rx + r2, ry + ry2), outline=1)
        self._ripples = alive

        # 底部水面反光微纹
        for wx in range(6, 122, 10):
            if (wx + int(now * 4) * 3) % 20 < 10:
                d.line((wx, 60, wx + 4, 60), fill=1)
        return im.tobytes()

    # ---------------- 9. AI 自动街机（精细小恐龙跑酷） ----------------
    def _render_arcade(self, _state: dict) -> bytes:
        im, d = self._canvas()
        now = time.monotonic()
        dt = min(0.18, max(0.01, now - self._dino_tick))
        self._dino_tick = now

        speed = 56.0
        for i in range(len(self._dino_obs)):
            self._dino_obs[i] -= speed * dt
            if self._dino_obs[i] < -14:
                farthest = max(self._dino_obs)
                self._dino_obs[i] = max(130.0, farthest + random.uniform(54.0, 90.0))
                self._dino_score += 10
                if self._dino_score > self._dino_hi:
                    self._dino_hi = self._dino_score

        nearest = min((ox for ox in self._dino_obs if ox >= 12.0), default=999.0)
        if self._dino_y == 0.0 and 16.0 <= nearest <= 36.0:
            self._dino_vy = 86.0

        if self._dino_y > 0.0 or self._dino_vy > 0.0:
            self._dino_y += self._dino_vy * dt
            self._dino_vy -= 260.0 * dt
            if self._dino_y <= 0.0:
                self._dino_y = 0.0
                self._dino_vy = 0.0

        # 天空慢速云朵与月牙星星
        cx1 = 128 - (int(now * 10) % 150)
        cx2 = 128 - ((int(now * 7) + 75) % 150)
        self._h["draw_sprite"](d, cx1, 14, CLOUD_SPR, scale=1, fill=1)
        self._h["draw_sprite"](d, cx2, 22, CLOUD_SPR, scale=1, fill=1)
        d.point((38, 12), fill=1)
        d.point((96, 16), fill=1)

        # 地面砂砾与路基线
        d.line((0, 54, 127, 54), fill=1)
        for gx in range(0, 128, 10):
            px = (gx - int(now * speed)) % 128
            d.line((px, 57, min(127, px + 2), 57), fill=1)
            d.point(((px + 5) % 128, 60), fill=1)

        sprite = DINO_A if (int(now * 10) % 2 == 0 or self._dino_y > 0.5) else DINO_B
        dy = 29 - int(round(self._dino_y))
        self._h["draw_sprite"](d, 10, dy, sprite, scale=2, fill=1)

        for ox in self._dino_obs:
            ix = int(round(ox))
            if -12 <= ix < 128:
                self._h["draw_sprite"](d, ix, 38, CACTUS_SPR, scale=2, fill=1)

        self._pill(d, 3, 2, f"HI {self._dino_hi:04d}")
        sc_txt = f"{self._dino_score:04d}"
        self._h["draw_px_text"](d, 125 - self._h["px_text_width"](sc_txt), 3, sc_txt, scale=1, fill=1)
        return im.tobytes()

    # ---------------- 10. 壁炉雪景（砖砌拱形壁炉 + 摇曳火焰 + 双格雪窗） ----------------
    def _render_cozy(self, _state: dict) -> bytes:
        im, d = self._canvas()
        px_buf = im.load()
        now = time.monotonic()
        dt = min(0.2, max(0.01, now - self._cozy_tick))
        self._cozy_tick = now

        # 左半边：拱形砖墙壁炉 + 壁炉架
        d.rectangle((2, 14, 62, 18), fill=1)   # 壁炉台架
        d.rectangle((5, 19, 59, 60), outline=1)
        # 砖石抖动肌理外框
        for py in range(20, 60):
            for px in range(6, 59):
                if not (13 <= px <= 51 and 27 <= py <= 56):
                    if (py % 5 == 0) or ((px + (py // 5) * 4) % 9 == 0):
                        px_buf[px, py] = 1
        # 炉膛黑洞 + 原木 + 柔和分层火焰
        d.rectangle((13, 27, 51, 56), fill=0, outline=1)
        d.rectangle((18, 52, 46, 55), fill=1)
        for fx in range(19, 46):
            env = math.sin(((fx - 19) / 26.0) * math.pi)
            flicker = 0.5 + 0.5 * math.sin(now * 10.5 + fx * 0.55)
            h = int(round(6 + 15 * env * (0.55 + 0.45 * flicker)))
            d.line((fx, 51, fx, 51 - h), fill=1)
        # 火焰内层亮暗对比心
        for fx in range(26, 39):
            env = math.sin(((fx - 26) / 12.0) * math.pi)
            ih = int(round(4 + 6 * env * (0.6 + 0.4 * math.cos(now * 12.0 + fx))))
            d.line((fx, 51, fx, 51 - ih), fill=0)
        # 壁炉架上的小咖啡杯
        d.rectangle((12, 8, 18, 13), fill=1)
        d.point((19, 10), fill=1)
        s_y = 6 - (int(now * 3) % 3)
        d.point((15, s_y), fill=1)

        # 上升火星
        for em in self._embers:
            em[1] -= em[2] * dt
            if em[1] < 28:
                em[0] = random.uniform(22, 42)
                em[1] = 48.0
            d.point((int(em[0] + math.sin(now * 5 + em[1]) * 1.4), int(em[1])), fill=1)

        # 右半边：深冬夜雪窗景（弯月 + 层叠雪松 + 飘雪）
        d.rectangle((68, 5, 124, 59), outline=1)
        d.rectangle((70, 7, 122, 57), outline=1)
        # 月牙与微星
        d.ellipse((106, 11, 115, 20), fill=1)
        d.ellipse((109, 10, 118, 19), fill=0)
        # 窗外层叠雪松剪影
        for tx, tw, th in ((81, 10, 18), (97, 8, 14), (112, 9, 21)):
            for layer in range(3):
                ly = 56 - layer * (th // 3)
                lw = max(2, tw - layer * 2)
                d.polygon([(tx - lw, ly), (tx, ly - th // 2), (tx + lw, ly)], fill=1)
        # 窗棂十字
        d.line((96, 7, 96, 57), fill=1)
        d.line((70, 32, 122, 32), fill=1)

        for fl in self._flakes:
            fl[1] += fl[2] * dt
            fl[0] -= 3.5 * dt
            if fl[1] > 55 or fl[0] < 72:
                fl[0] = random.uniform(73, 120)
                fl[1] = 9.0
            d.point((int(fl[0]), int(fl[1])), fill=1)
        return im.tobytes()

    # ---------------- 11. Joy Division 脉冲山脉（经典专辑印刷级层次感） ----------------
    def _render_joy_division(self, state: dict) -> bytes:
        im, d = self._canvas()
        t = time.monotonic()
        bands = state.get("audio_bands") or []
        audio_boost = sum(bands[:8]) / 8.0 if bands else 0.0

        for row in range(9):
            yb = 18 + row * 5
            poly = [(12, LCD_HEIGHT - 1)]
            ridge = []
            for x in range(12, 117, 2):
                env = math.exp(-(((x - 64) / 21.0) ** 2))
                # 主脉冲 + 尖锐次级地震波纹
                h1 = max(0.0, math.sin(x * 0.24 + t * 2.1 + row * 1.4))
                h2 = max(0.0, math.cos(x * 0.53 - t * 3.2 + row * 2.3)) * 0.55
                amp = (2.5 + audio_boost * 10.0) * env * (0.4 + h1 + h2) + (0.6 if row % 2 == 0 else 0.3) * abs(math.sin(x * 0.7 + row))
                py = max(3, min(61, int(round(yb - amp))))
                poly.append((x, py))
                ridge.append((x, py))
            poly.append((116, LCD_HEIGHT - 1))
            d.polygon(poly, fill=0)
            d.line(ridge, fill=1)
        return im.tobytes()

    # ---------------- 12. Raycasting 3D 迷宫（Bayer 景深明暗 + 墙缝边框 + 小地图） ----------------
    def _render_maze_3d(self, _state: dict) -> bytes:
        im, d = self._canvas()
        px_buf = im.load()
        now = time.monotonic()
        dt = min(0.18, max(0.01, now - self._cam3d_tick))
        self._cam3d_tick = now

        dirs = [(1.0, 0.0), (0.0, 1.0), (-1.0, 0.0), (0.0, -1.0)]
        dx, dy = dirs[self._cam3d_dir_idx]
        nx = self._cam3d_x + dx * 0.95 * dt
        ny = self._cam3d_y + dy * 0.95 * dt
        ahead_x = int(nx + dx * 0.44)
        ahead_y = int(ny + dy * 0.44)
        if 0 <= ahead_y < 11 and 0 <= ahead_x < 11 and self._map3d[ahead_y][ahead_x] == "0":
            self._cam3d_x, self._cam3d_y = nx, ny
        else:
            self._cam3d_x = int(self._cam3d_x) + 0.5
            self._cam3d_y = int(self._cam3d_y) + 0.5
            for turn in (1, 3, 2):
                cand = (self._cam3d_dir_idx + turn) % 4
                tx = int(self._cam3d_x + dirs[cand][0])
                ty = int(self._cam3d_y + dirs[cand][1])
                if 0 <= ty < 11 and 0 <= tx < 11 and self._map3d[ty][tx] == "0":
                    self._cam3d_dir_idx = cand
                    break

        target_ang = self._cam3d_dir_idx * (math.pi / 2.0)
        diff = (target_ang - self._cam3d_ang + math.pi) % (2.0 * math.pi) - math.pi
        self._cam3d_ang += diff * min(1.0, dt * 6.5)

        fov = 1.05
        prev_perp = 9.0
        prev_cell = (-1, -1)
        for x in range(LCD_WIDTH):
            ray_ang = self._cam3d_ang - fov / 2.0 + (x / LCD_WIDTH) * fov
            rx, ry = math.cos(ray_ang), math.sin(ray_ang)
            dist = 0.05
            hit_side = False
            hit_cell = (-1, -1)
            while dist < 8.5:
                px = self._cam3d_x + rx * dist
                py = self._cam3d_y + ry * dist
                mx, my = int(px), int(py)
                if not (0 <= my < 11 and 0 <= mx < 11) or self._map3d[my][mx] == "1":
                    fx, fy = px - mx, py - my
                    hit_side = min(fx, 1.0 - fx) < min(fy, 1.0 - fy)
                    hit_cell = (mx, my)
                    break
                dist += 0.045

            perp = max(0.28, dist * math.cos(ray_ang - self._cam3d_ang))
            wall_h = min(62, int(44.0 / perp))
            y0 = max(0, 32 - wall_h // 2)
            y1 = min(63, 32 + wall_h // 2)

            # 墙顶/底边缘线条 + 砖块拐角竖边线
            px_buf[x, y0] = 1
            px_buf[x, y1] = 1
            is_edge = (abs(perp - prev_perp) > 0.35) or (hit_cell != prev_cell and (hit_cell[0] != prev_cell[0] and hit_cell[1] != prev_cell[1]))
            shade = max(0.08, min(0.85, (1.0 - perp / 6.5) * (0.9 if hit_side else 0.45)))
            for y in range(y0 + 1, y1):
                if is_edge:
                    px_buf[x, y] = 1
                elif _dither_on(x, y, shade):
                    px_buf[x, y] = 1
            # 地面微弱深度透视点阵
            for y in range(y1 + 2, 64, 4):
                if (x + y) % 7 == 0:
                    px_buf[x, y] = 1
            prev_perp = perp
            prev_cell = hit_cell

        # 右上角微型小地图
        mm_x, mm_y = 104, 2
        d.rectangle((mm_x - 1, mm_y - 1, mm_x + 22, mm_y + 22), fill=0, outline=1)
        for ry in range(11):
            for rx in range(11):
                if self._map3d[ry][rx] == "1":
                    d.rectangle((mm_x + rx * 2, mm_y + ry * 2, mm_x + rx * 2 + 1, mm_y + ry * 2 + 1), fill=1)
        px_m = mm_x + int(self._cam3d_x * 2)
        py_m = mm_y + int(self._cam3d_y * 2)
        if int(now * 6) % 2 == 0:
            d.rectangle((px_m - 1, py_m - 1, px_m + 1, py_m + 1), fill=1)
        return im.tobytes()

    # ---------------- 13. 双声道模拟 VU 表头（高质感表盘 + 2px 指针） ----------------
    def _render_vu_meter(self, state: dict) -> bytes:
        im, d = self._canvas()
        px_buf = im.load()
        t = time.monotonic()
        bands = state.get("audio_bands") or []
        if bands and sum(bands) > 0.05:
            tgt_l = min(1.0, sum(bands[:8]) / 5.0)
            tgt_r = min(1.0, sum(bands[8:]) / 6.5)
        else:
            tgt_l = 0.28 + 0.22 * math.sin(t * 2.1)
            tgt_r = 0.28 + 0.22 * math.cos(t * 1.7)

        self._vu_l += (tgt_l - self._vu_l) * 0.42
        self._vu_r += (tgt_r - self._vu_r) * 0.42

        for idx, (cx, val, tag) in enumerate(((31, self._vu_l, "CH-L"), (96, self._vu_r, "CH-R"))):
            x0, x1 = idx * 65 + 2, idx * 65 + 60
            d.rectangle((x0, 2, x1, 61), outline=1)
            # 顶部反白徽章条
            d.rectangle((x0, 2, x1, 11), fill=1)
            self._h["draw_px_text"](d, x0 + 4, 3, tag, scale=1, fill=0)
            self._h["draw_px_text"](d, x1 - 14, 3, "VU", scale=1, fill=0)

            cy, r = 53, 28
            # 平滑圆弧刻度 + 过载区（右侧加粗刻度段）
            self._draw_smooth_arc(px_buf, cx, cy, r, 224, 292, thick=1)
            self._draw_smooth_arc(px_buf, cx, cy, r, 292, 316, thick=2)
            for td in range(224, 317, 11):
                tr = math.radians(td)
                r_in = r - (5 if td in (224, 268, 316) else 3)
                d.line((
                    cx + int(round(math.cos(tr) * r_in)),
                    cy + int(round(math.sin(tr) * r_in)),
                    cx + int(round(math.cos(tr) * r)),
                    cy + int(round(math.sin(tr) * r)),
                ), fill=1)

            ang = math.radians(225 + max(0.0, min(1.0, val)) * 90.0)
            nx = cx + int(round(math.cos(ang) * (r - 2)))
            ny = cy + int(round(math.sin(ang) * (r - 2)))
            d.line((cx, cy, nx, ny), fill=1)
            d.line((cx + 1, cy, nx, ny), fill=1)
            d.ellipse((cx - 4, cy - 4, cx + 4, cy + 4), fill=1)
            d.point((cx, cy), fill=0)
        return im.tobytes()

    # ---------------- 14. 撞角弹跳 Logo（实心胶囊徽章 + 尾迹 + 死角烟花） ----------------
    def _render_dvd_bounce(self, _state: dict) -> bytes:
        im, d = self._canvas()
        now = time.monotonic()
        dt = min(0.2, max(0.01, now - self._dvd_tick))
        self._dvd_tick = now

        bw, bh = 44, 16
        self._dvd_x += self._dvd_vx * dt
        self._dvd_y += self._dvd_vy * dt

        hit_x = False
        hit_y = False
        if self._dvd_x <= 2:
            self._dvd_x = 2.0
            self._dvd_vx = abs(self._dvd_vx)
            hit_x = True
        elif self._dvd_x >= LCD_WIDTH - bw - 3:
            self._dvd_x = float(LCD_WIDTH - bw - 3)
            self._dvd_vx = -abs(self._dvd_vx)
            hit_x = True

        if self._dvd_y <= 2:
            self._dvd_y = 2.0
            self._dvd_vy = abs(self._dvd_vy)
            hit_y = True
        elif self._dvd_y >= LCD_HEIGHT - bh - 3:
            self._dvd_y = float(LCD_HEIGHT - bh - 3)
            self._dvd_vy = -abs(self._dvd_vy)
            hit_y = True

        if hit_x and hit_y:
            self._dvd_corners += 1
            self._dvd_celebrate_until = now + 1.4

        bx, by = int(round(self._dvd_x)), int(round(self._dvd_y))
        self._dvd_trail.append((bx + bw // 2, by + bh // 2))
        if len(self._dvd_trail) > 14:
            self._dvd_trail.pop(0)

        self._hud_corners(d, m=0, arm=6)
        for ti, (tx, ty) in enumerate(self._dvd_trail[:-1]):
            if ti % 2 == 0:
                d.point((tx, ty), fill=1)

        # 实心反白胶囊徽章（带迷你 Clawd 轮廓 + 文字）
        d.rectangle((bx, by, bx + bw, by + bh), fill=1)
        d.point((bx, by), fill=0)
        d.point((bx + bw, by), fill=0)
        d.point((bx, by + bh), fill=0)
        d.point((bx + bw, by + bh), fill=0)
        self._h["draw_official_clawd"](d, bx + 4, by + 3, w=17, h=10, fill=0)
        self._h["draw_px_text"](d, bx + 23, by + 5, "DVD", scale=1, fill=0)

        if now < self._dvd_celebrate_until:
            cx_c, cy_c = bx + bw // 2, by + bh // 2
            for k in range(8):
                a = k * (math.pi / 4.0) + now * 3.0
                d.line((
                    cx_c + int(round(math.cos(a) * 14)),
                    cy_c + int(round(math.sin(a) * 14)),
                    cx_c + int(round(math.cos(a) * 24)),
                    cy_c + int(round(math.sin(a) * 24)),
                ), fill=1)

        self._h["draw_px_text"](d, 90, 3, f"HIT {self._dvd_corners}", scale=1, fill=1)
        return im.tobytes()

    # ---------------- 15. 迷宫生成与寻路（1px 精密细墙 + 高亮路径） ----------------
    def _ms_reset(self):
        self._ms_w = 27
        self._ms_h = 13
        # 记录每个格点的已打通方向（用于绘 1px 细墙：极清晰！）
        self._ms_open: set[tuple[int, int, int, int]] = set()
        self._ms_carve_seen = {(0, 0)}
        self._ms_carve_stack = [(0, 0)]
        self._ms_phase = "carve"
        self._ms_visited = {(0, 0)}
        self._ms_parent: dict[tuple[int, int], tuple[int, int]] = {}
        self._ms_queue = [(0, 0)]
        self._ms_path: list[tuple[int, int]] = []
        self._ms_done_until = 0.0
        # 预先雕刻约一半迷宫，避免切入时大面积空白网格
        self._ms_advance_carve(180)

    def _ms_advance_carve(self, steps: int):
        for _ in range(steps):
            if not self._ms_carve_stack:
                self._ms_phase = "solve"
                self._ms_queue = [(0, 0)]
                self._ms_visited = {(0, 0)}
                self._ms_parent = {}
                return
            cur = self._ms_carve_stack[-1]
            nbrs = [n for n in self._ms_neighbors(*cur) if n not in self._ms_carve_seen]
            if nbrs:
                nxt = random.choice(nbrs)
                self._ms_open.add(self._ms_edge(cur, nxt))
                self._ms_carve_seen.add(nxt)
                self._ms_carve_stack.append(nxt)
            else:
                self._ms_carve_stack.pop()

    def _ms_neighbors(self, x: int, y: int):
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nx, ny = x + dx, y + dy
            if 0 <= nx < self._ms_w and 0 <= ny < self._ms_h:
                yield nx, ny

    def _ms_edge(self, a: tuple[int, int], b: tuple[int, int]) -> tuple[int, int, int, int]:
        return (a[0], a[1], b[0], b[1]) if a < b else (b[0], b[1], a[0], a[1])

    def _render_maze_solver(self, _state: dict) -> bytes:
        im, d = self._canvas()
        now = time.monotonic()
        if self._ms_phase == "carve":
            self._ms_advance_carve(10)
        elif self._ms_phase == "solve":
            goal = (self._ms_w - 1, self._ms_h - 1)
            for _ in range(6):
                if not self._ms_queue:
                    self._ms_reset()
                    break
                cur = self._ms_queue.pop(0)
                if cur == goal:
                    path = []
                    node = goal
                    while node in self._ms_parent:
                        path.append(node)
                        node = self._ms_parent[node]
                    path.append((0, 0))
                    self._ms_path = path
                    self._ms_phase = "show"
                    self._ms_done_until = now + 1.8
                    break
                for nxt in self._ms_neighbors(*cur):
                    if self._ms_edge(cur, nxt) in self._ms_open and nxt not in self._ms_visited:
                        self._ms_visited.add(nxt)
                        self._ms_parent[nxt] = cur
                        self._ms_queue.append(nxt)
        elif now >= self._ms_done_until:
            self._ms_reset()

        ox, oy, cell = 10, 6, 4
        gw, gh = self._ms_w * cell, self._ms_h * cell
        d.rectangle((ox, oy, ox + gw, oy + gh), outline=1)
        for y in range(self._ms_h):
            for x in range(self._ms_w):
                px, py = ox + x * cell, oy + y * cell
                if x + 1 < self._ms_w and self._ms_edge((x, y), (x + 1, y)) not in self._ms_open:
                    d.line((px + cell, py, px + cell, py + cell), fill=1)
                if y + 1 < self._ms_h and self._ms_edge((x, y), (x, y + 1)) not in self._ms_open:
                    d.line((px, py + cell, px + cell, py + cell), fill=1)
                if self._ms_phase == "solve" and (x, y) in self._ms_visited:
                    d.point((px + 2, py + 2), fill=1)

        if self._ms_path:
            pts = [(ox + x * cell + 2, oy + y * cell + 2) for x, y in self._ms_path]
            d.line(pts, fill=1, width=2)
        d.rectangle((ox + 1, oy + 1, ox + 3, oy + 3), fill=1)
        ex, ey = ox + (self._ms_w - 1) * cell + 1, oy + (self._ms_h - 1) * cell + 1
        d.rectangle((ex, ey, ex + 2, ey + 2), fill=1)
        return im.tobytes()

    # ---------------- 16. 机械咬合齿轮（厚实梯形齿轮廓 + 镂空轮辐） ----------------
    def _draw_chunky_gear(self, px_buf, cx: int, cy: int, r_out: float, r_root: float, teeth: int, angle: float):
        x0, x1 = max(0, int(cx - r_out - 2)), min(LCD_WIDTH - 1, int(cx + r_out + 2))
        y0, y1 = max(0, int(cy - r_out - 2)), min(LCD_HEIGHT - 1, int(cy + r_out + 2))
        r_hole = r_root * 0.28
        r_spoke_in = r_root * 0.42
        r_spoke_out = r_root * 0.72
        for py in range(y0, y1 + 1):
            dy = py - cy
            for px in range(x0, x1 + 1):
                dx = px - cx
                r = math.hypot(dx, dy)
                if r > r_out or r < r_hole:
                    continue
                ang = (math.atan2(dy, dx) - angle) % (2.0 * math.pi)
                # 齿形方波带倾角
                tooth_phase = (ang * teeth / (2.0 * math.pi)) % 1.0
                lim_r = r_out if tooth_phase < 0.46 else r_root
                if r > lim_r:
                    continue
                # 轮盘 4 窗口镂空
                if r_spoke_in < r < r_spoke_out:
                    sp = (ang * 4.0 / (2.0 * math.pi)) % 1.0
                    if 0.16 < sp < 0.84:
                        continue
                px_buf[px, py] = 1

    def _render_gears(self, _state: dict) -> bytes:
        im, d = self._canvas()
        px_buf = im.load()
        t = time.monotonic()

        self._draw_chunky_gear(px_buf, 31, 31, 21, 17, 12, t * 0.9)
        self._draw_chunky_gear(px_buf, 65, 22, 15, 11, 8, -t * 1.35 + 0.35)
        self._draw_chunky_gear(px_buf, 96, 33, 19, 15, 10, t * 1.08 + 0.12)
        self._draw_chunky_gear(px_buf, 58, 50, 11, 8, 6, -t * 1.8 + 0.4)

        # 底部支架轴线与边框微点缀
        d.line((31, 31, 65, 22), fill=0)
        d.line((65, 22, 96, 33), fill=0)
        self._hud_corners(d, m=2, arm=5)
        return im.tobytes()

    # ---------------- 17. 心跳监护仪（医用网格背景 + 跳动红心 + 多波峰心电） ----------------
    def _advance_ecg_sample(self, bpm: int):
        beat_hz = bpm / 60.0
        self._ecg_phase = (self._ecg_phase + beat_hz * (1.0 / 38.0)) % 1.0
        p = self._ecg_phase
        if 0.10 <= p < 0.17:
            y = 43 - 4
        elif 0.24 <= p < 0.27:
            y = 43 + 4
        elif 0.27 <= p < 0.31:
            y = 43 - 23
            self._ecg_flash_until = time.monotonic() + 0.18
        elif 0.31 <= p < 0.35:
            y = 43 + 8
        elif 0.44 <= p < 0.55:
            y = 43 - 6
        else:
            y = 43
        self._ecg_x = (self._ecg_x + 1) % LCD_WIDTH
        self._ecg_buf[self._ecg_x] = y

    def _render_ecg(self, state: dict) -> bytes:
        im, d = self._canvas()
        now = time.monotonic()
        dt = min(0.18, max(0.01, now - self._ecg_tick))
        self._ecg_tick = now

        cpu = int((state.get("hw") or {}).get("cpu_pct", 28))
        bpm = 64 + int(cpu * 0.7)
        steps = max(2, int(round(dt * 38.0)))
        for _ in range(steps):
            self._advance_ecg_sample(bpm)

        # 医院示波背景微点阵网格
        for gy in range(18, 62, 8):
            for gx in range(4, 126, 8):
                d.point((gx, gy), fill=1)

        gap = {(self._ecg_x + k) % LCD_WIDTH for k in range(1, 10)}
        for x in range(1, LCD_WIDTH):
            if x not in gap and (x - 1) not in gap:
                d.line((x - 1, self._ecg_buf[x - 1], x, self._ecg_buf[x]), fill=1)
        d.ellipse((self._ecg_x - 2, self._ecg_buf[self._ecg_x] - 2, self._ecg_x + 2, self._ecg_buf[self._ecg_x] + 2), fill=1)

        self._pill(d, 3, 2, "ECG")
        h_scale = 2 if now < self._ecg_flash_until else 1
        hx = 74 if h_scale == 1 else 70
        hy = 3 if h_scale == 1 else 0
        self._h["draw_sprite"](d, hx, hy, HEART_MINI, scale=h_scale, fill=1)
        bpm_s = f"{bpm} BPM"
        self._h["draw_px_text"](d, 125 - self._h["px_text_width"](bpm_s), 3, bpm_s, scale=1, fill=1)
        return im.tobytes()

    # ---------------- 18. 洛伦兹蝴蝶（饱满双翼混沌吸引子） ----------------
    def _step_lorenz(self, dt: float = 0.008):
        sigma, rho, beta = 10.0, 28.0, 8.0 / 3.0
        dx = sigma * (self._ly - self._lx)
        dy = self._lx * (rho - self._lz) - self._ly
        dz = self._lx * self._ly - beta * self._lz
        self._lx += dx * dt
        self._ly += dy * dt
        self._lz += dz * dt
        self._lorenz_pts.append((self._lx, self._ly, self._lz))
        if len(self._lorenz_pts) > 640:
            self._lorenz_pts.pop(0)

    def _render_lorenz(self, _state: dict) -> bytes:
        im, d = self._canvas()
        t = time.monotonic()
        for _ in range(2):
            self._step_lorenz(0.008)
        ca, sa = math.cos(t * 0.38), math.sin(t * 0.38)
        proj = []
        for x, y, z in self._lorenz_pts:
            xr = x * ca - y * sa
            sx = int(round(68 + xr * 2.15))
            sy = int(round(60 - (z - 2.0) * 1.12))
            proj.append((max(1, min(126, sx)), max(2, min(62, sy))))

        tail = len(proj) // 4
        # 早段虚线淡入，主体 3/4 饱满实线绘出完整双翼
        for pt in proj[:tail:2]:
            d.point(pt, fill=1)
        d.line(proj[tail:], fill=1)
        hx, hy = proj[-1]
        d.ellipse((hx - 2, hy - 2, hx + 2, hy + 2), fill=1)
        self._pill(d, 2, 2, "LORENZ")
        return im.tobytes()

    # ---------------- 19. 像素鱼缸（神仙鱼群 + 摇曳水草 + 立体气泡 + 小螃蟹） ----------------
    def _render_aquarium(self, _state: dict) -> bytes:
        im, d = self._canvas()
        px_buf = im.load()
        now = time.monotonic()
        dt = min(0.2, max(0.01, now - self._aqua_tick))
        self._aqua_tick = now

        # 水面波浪
        for x in range(128):
            wy = 6 + int(round(math.sin(x * 0.14 + now * 2.6)))
            px_buf[x, wy] = 1

        # 沙丘底床（Bayer 点阵填充质感）
        for x in range(128):
            sh = 56 + int(round(1.8 * math.sin(x * 0.08)))
            px_buf[x, sh] = 1
            for y in range(sh + 1, 64):
                if _dither_on(x, y, 0.35):
                    px_buf[x, y] = 1

        # 珊瑚与宽叶摇曳水草
        for bx, h in ((12, 24), (21, 17), (108, 25), (117, 18)):
            for seg in range(0, h, 2):
                sway = int(round(math.sin(now * 2.2 + seg * 0.25 + bx) * (seg / 8.0)))
                sx, sy = bx + sway, 56 - seg
                d.rectangle((sx, sy, sx + 1, sy + 1), fill=1)

        # 游动大/小鱼群
        for f in self._fish:
            f["x"] += f["dir"] * f["spd"] * dt
            if f["x"] > 114:
                f["dir"] = -1
            elif f["x"] < 4:
                f["dir"] = 1
            by = int(round(f["y"] + math.sin(now * 2.4 + f["x"] * 0.1) * 2.0))
            if f["big"]:
                sp = ANGELFISH_R if f["dir"] > 0 else ANGELFISH_L
            else:
                sp = TINYFISH_R if f["dir"] > 0 else TINYFISH_L
            self._h["draw_sprite"](d, int(round(f["x"])), by, sp, scale=1, fill=1)

        # 空心圆形大气泡 + 小气泡
        for b in self._bubbles:
            b[1] -= 10.5 * dt
            if b[1] < 9:
                b[0] = random.uniform(14, 114)
                b[1] = 53.0
            bx = int(b[0] + math.sin(now * 4 + b[1]) * 1.2)
            by = int(b[1])
            if b[2]:
                d.ellipse((bx - 1, by - 1, bx + 1, by + 1), outline=1)
            else:
                d.point((bx, by), fill=1)

        # 沙地巡逻小螃蟹
        self._aqua_crab_x += self._aqua_crab_dir * 7.5 * dt
        if self._aqua_crab_x >= 92:
            self._aqua_crab_dir = -1
        elif self._aqua_crab_x <= 32:
            self._aqua_crab_dir = 1
        self._h["draw_official_clawd"](
            d, int(round(self._aqua_crab_x)), 46, w=18, h=11, fill=1, leg_phase=(int(now * 4) % 2) + 1
        )
        return im.tobytes()

    # ---------------- 20. 夜行列车窗景（车厢内吊环/桌角 + Bayer 晚空 + 天际线灯火） ----------------
    def _render_train(self, _state: dict) -> bytes:
        im, d = self._canvas()
        px_buf = im.load()
        t = time.monotonic()

        # 夜空微渐层 Bayer 星点与弯月
        for py in range(6, 28):
            lvl = max(0.0, (24 - py) / 140.0)
            for px in range(6, 122):
                if _dither_on(px, py, lvl):
                    px_buf[px, py] = 1
        d.ellipse((94, 9, 106, 21), fill=1)
        d.ellipse((98, 8, 109, 19), fill=0)

        # 远山剪影（慢视差）
        for x in range(4, 124):
            my = 42 - int(round(6 * max(0.0, math.sin((x + int(t * 3)) * 0.045))))
            d.line((x, my, x, 50), fill=1)

        # 中景夜间都市大楼（实心剪影 + 亮起窗户）
        buildings = [(14, 17), (10, 23), (17, 14), (13, 26), (15, 19), (12, 21)]
        bx_cur = -int(t * 20) % 81
        for rep in range(3):
            x = bx_cur + rep * 81 - 81
            for w, h in buildings:
                if -18 < x < 126:
                    d.rectangle((x, 51 - h, x + w - 2, 51), fill=0, outline=1)
                    for wy in range(53 - h, 49, 4):
                        for wx in range(x + 2, x + w - 4, 4):
                            if (wx * 3 + wy * 5) % 4 != 0:
                                d.rectangle((wx, wy, wx + 1, wy + 1), fill=1)
                x += w

        # 近景电线杆极速掠过
        d.line((4, 24, 123, 24), fill=1)
        pole_x = 126 - (int(t * 105) % 126)
        d.line((pole_x, 4, pole_x, 51), fill=1)
        d.line((pole_x - 3, 24, pole_x + 3, 24), fill=1)

        # 列车前景车厢内壁 + 小桌沿咖啡 + 晃动吊环
        d.rectangle((0, 0, 127, 63), fill=None, outline=1, width=3)
        d.rectangle((3, 52, 124, 60), fill=1)
        # 车厢顶部晃动拉手环
        sway = int(round(math.sin(t * 3.2) * 2))
        d.line((22, 3, 22 + sway, 13), fill=1)
        d.ellipse((19 + sway, 13, 25 + sway, 19), outline=1)
        return im.tobytes()

    # ---------------- 21. 黑洞吸积盘（Gargantua 引力透镜与 Bayer 吸积环） ----------------
    def _render_black_hole(self, _state: dict) -> bytes:
        im, d = self._canvas()
        px_buf = im.load()
        now = time.monotonic()
        dt = min(0.2, max(0.01, now - self._bh_tick))
        self._bh_tick = now
        cx, cy = 64, 32

        # 后方引力透镜拱光环与吸积盘（Bayer 点阵辉光）
        for py in range(4, 60):
            for px in range(10, 118):
                dx, dy = px - cx, py - cy
                # 扁平吸积盘距离
                disk_d = abs(math.hypot(dx, dy * 3.4) - 32.0)
                # 球形引力透镜上下光环距离
                lens_d = abs(math.hypot(dx, dy * 1.12) - 16.0)
                lvl = max(0.0, 1.0 - disk_d / 11.0) * 0.85
                lvl = max(lvl, max(0.0, 1.0 - lens_d / 4.0) * 0.7)
                if lvl > 0.08 and _dither_on(px, py, lvl):
                    px_buf[px, py] = 1

        # 吸入粒子拖尾
        for p in self._dust:
            p[0] += p[2] * dt * (28.0 / max(9.0, p[1]))
            p[1] -= 4.5 * dt
            if p[1] < 13.0:
                p[0] = random.uniform(0, 2 * math.pi)
                p[1] = random.uniform(35.0, 50.0)
            px = cx + int(round(math.cos(p[0]) * p[1]))
            py = cy + int(round(math.sin(p[0]) * p[1] * 0.30))
            if 0 <= px < LCD_WIDTH and 0 <= py < LCD_HEIGHT:
                px_buf[px, py] = 1

        # 事件视界黑洞内核（仅遮挡后半盘，留出前方跨过赤道的亮带）
        d.ellipse((cx - 12, cy - 12, cx + 12, cy + 12), fill=0, outline=1)
        d.ellipse((cx - 11, cy - 11, cx + 11, cy + 11), fill=0, outline=1)

        # 前半炽热赤道吸积带跨过黑球前方
        for py in range(cy, cy + 10):
            for px in range(cx - 46, cx + 47):
                dx, dy = px - cx, py - cy
                dist = math.hypot(dx, dy * 3.6)
                if 20.0 <= dist <= 45.0:
                    lvl = 1.0 - abs(dist - 31.0) / 14.0
                    if _dither_on(px, py, min(1.0, lvl * 1.15)):
                        px_buf[px, py] = 1
        d.arc((cx - 44, cy - 9, cx + 44, cy + 9), start=0, end=180, fill=1)
        return im.tobytes()

    # ---------------- 22. 黑客终端流（饱满总线监视面板） ----------------
    def _render_hex_term(self, _state: dict) -> bytes:
        im, d = self._canvas()
        now = time.monotonic()
        if now - self._hex_last >= 0.45:
            self._hex_last = now
            self._hex_lines.append(random.choice(self._hex_pool))
            if len(self._hex_lines) > 4:
                self._hex_lines.pop(0)

        # 顶栏反白总线标题
        d.rectangle((0, 0, 127, 10), fill=1)
        self._h["draw_px_text"](d, 3, 2, "BUS://921600  LIVE", scale=1, fill=0)

        for idx, line in enumerate(self._hex_lines):
            self._h["draw_px_text"](d, 3, 14 + idx * 9, line, scale=1, fill=1)

        # 右侧迷你总线活动条
        d.line((108, 12, 108, 50), fill=1)
        for bi in range(4):
            bw = 4 + ((int(now * 7) + bi * 5) % 12)
            d.rectangle((111, 15 + bi * 9, 111 + bw, 20 + bi * 9), fill=1)

        # 底部进度条与闪烁光标
        pct = (now * 0.35) % 1.0
        d.rectangle((3, 54, 114, 60), outline=1)
        fw = int(round(107 * pct))
        if fw > 0:
            d.rectangle((5, 56, 5 + fw, 58), fill=1)
        if int(now * 3) % 2 == 0:
            d.rectangle((118, 54, 124, 60), fill=1)
        return im.tobytes()

    # =========================================================================
    # 新增：音乐可视化专属合集 (23 ~ 28)
    # =========================================================================
    def _sample_audio(self, state: dict, now: float) -> tuple[list[float], list[float], float, float, float, bool, str, int]:
        """平滑整理 20 频段实况音频数据，并返回 (bands, peaks, bass, mid, high, playing, title, scroll_px)。"""
        dt = min(0.2, max(0.01, now - self._aud_tick))
        self._aud_tick = now

        raw_bands = state.get("audio_bands") or [0.0] * 20
        raw_peaks = state.get("audio_peaks") or [0.0] * 20
        playing = bool(state.get("audio_playing", False))
        title = str(state.get("audio_title") or ("PLAYING" if playing else "STANDBY"))

        if title != self._aud_last_title:
            self._aud_last_title = title
            self._aud_title_since = now
        t_el = max(0.0, now - self._aud_title_since)
        scroll_px = 0 if t_el < 1.2 else int((t_el - 1.2) * 8.0)

        for i in range(20):
            target = max(0.0, min(1.0, float(raw_bands[i]) if i < len(raw_bands) else 0.0))
            pk_t = max(0.0, min(1.0, float(raw_peaks[i]) if i < len(raw_peaks) else target))
            # 起升灵敏、回落柔和
            rate = 18.0 if target > self._aud_bands[i] else 9.0
            a = 1.0 - math.exp(-dt * rate)
            self._aud_bands[i] += (target - self._aud_bands[i]) * a
            self._aud_peaks[i] = max(pk_t, self._aud_peaks[i] - dt * 0.42)

        bass = sum(self._aud_bands[:4]) / 4.0
        mid = sum(self._aud_bands[4:12]) / 8.0
        high = sum(self._aud_bands[12:20]) / 8.0
        active = playing or max(self._aud_bands) > 0.03

        if bass - self._aud_prev_bass > 0.09 and bass > 0.25:
            self._aud_beat = 1.0
        else:
            self._aud_beat = max(0.0, self._aud_beat - dt * 3.4)
        self._aud_prev_bass = bass

        if active:
            self._aud_spin += dt * (2.6 + bass * 1.4)
        target_arm = 1.0 if active else 0.0
        self._arm_pos += (target_arm - self._arm_pos) * (1.0 - math.exp(-dt * 6.5))

        return self._aud_bands, self._aud_peaks, bass, mid, high, active, title, scroll_px

    def _draw_clipped_title(self, dst: Image.Image, x0: int, y0: int, max_w: int, title: str, scroll_px: int, fill: int = 1):
        """将支持中英文跑马灯的歌名稳定裁剪到 [x0, x0 + max_w) 区域内。"""
        draw_fn = self._h.get("draw_mixed_text_scrolled")
        if draw_fn is None:
            self._h["draw_px_text"](ImageDraw.Draw(dst), x0, y0 + 2, title[: max(1, max_w // 6)], scale=1, fill=fill)
            return
        strip = Image.new("1", (LCD_WIDTH, 13), 0)
        pad_x = max(0, (LCD_WIDTH - max_w) // 2)
        draw_fn(strip, pad_x, 0, title, scroll_px=scroll_px, fill=1)
        spx = strip.load()
        dpx = dst.load()
        for yy in range(min(13, LCD_HEIGHT - y0)):
            if y0 + yy < 0:
                continue
            for xx in range(max_w):
                tx = x0 + xx
                sx = pad_x + xx
                if 0 <= tx < LCD_WIDTH and 0 <= sx < LCD_WIDTH and spx[sx, yy]:
                    dpx[tx, y0 + yy] = fill

    # ---------------- 23. 对称镜像频谱（上下镜像 + 悬浮峰值帽 + 歌名栏） ----------------
    def _render_mirror_eq(self, state: dict) -> bytes:
        im, d = self._canvas()
        now = time.monotonic()
        bands, peaks, bass, _mid, _high, active, title, scroll_px = self._sample_audio(state, now)

        # 顶栏：播放标志 + 裁剪歌名 + 右侧节拍心跳格
        if active and int(now * 4) % 2 == 0:
            d.polygon([(3, 2), (3, 9), (8, 5)], fill=1)
        elif active:
            d.polygon([(3, 3), (3, 8), (7, 5)], fill=1)
        else:
            d.rectangle((3, 2, 4, 8), fill=1)
            d.rectangle((6, 2, 7, 8), fill=1)

        self._draw_clipped_title(im, 12, 0, 102, title, scroll_px, fill=1)
        if self._aud_beat > 0.35:
            d.rectangle((120, 3, 124, 7), fill=1)
        else:
            d.rectangle((121, 4, 123, 6), outline=1)

        mid_y = 37
        d.line((3, mid_y, 124, mid_y), fill=1)
        px_buf = im.load()

        for i in range(20):
            bx = 4 + i * 6
            val = bands[i] if active else (0.06 + 0.04 * math.sin(now * 2.1 + i * 0.45))
            amp = max(1, min(22, int(round(val * 22.0))))
            # 上下镜像实心柱 + 高振幅顶端柔和渐变抖动
            for k in range(amp):
                yu = mid_y - 2 - k
                yd = mid_y + 2 + k
                solid = (k < amp - 3) or ((k & 1) == 0)
                if solid:
                    for xx in range(bx, bx + 4):
                        px_buf[xx, yu] = 1
                        px_buf[xx, yd] = 1
                else:
                    px_buf[bx + 1, yu] = 1
                    px_buf[bx + 2, yu] = 1
                    px_buf[bx + 1, yd] = 1
                    px_buf[bx + 2, yd] = 1

            if active:
                pk_amp = max(amp, min(24, int(round(peaks[i] * 24.0))))
                if pk_amp > amp + 1:
                    d.line((bx, mid_y - 2 - pk_amp, bx + 3, mid_y - 2 - pk_amp), fill=1)
                    d.line((bx, mid_y + 2 + pk_amp, bx + 3, mid_y + 2 + pk_amp), fill=1)
        return im.tobytes()

    # ---------------- 24. 环形声波雷达（360° 极坐标射线 + 低频鼓动核） ----------------
    def _render_radar_spec(self, state: dict) -> bytes:
        im, d = self._canvas()
        now = time.monotonic()
        bands, peaks, bass, mid, high, active, _title, _scroll_px = self._sample_audio(state, now)

        cx, cy = 40, 32
        r_core = 6 + int(round((bass if active else 0.12) * 5.0))
        d.ellipse((cx - r_core, cy - r_core, cx + r_core, cy + r_core), outline=1)
        if self._aud_beat > 0.45:
            d.ellipse((cx - 3, cy - 3, cx + 3, cy + 3), fill=1)
        else:
            d.point((cx, cy), fill=1)

        num_rays = 36
        rot = self._aud_spin * 0.25 if active else now * 0.15
        for ri in range(num_rays):
            ang = rot + ri * (2.0 * math.pi / num_rays)
            # 对称映射到 20 频段，保证圆环首尾衔接无断层
            b_idx = abs((ri % 20) - 10) * 2
            b_idx = min(19, b_idx)
            val = bands[b_idx] if active else (0.10 + 0.08 * math.sin(now * 2.4 + ri * 0.5))
            pk = peaks[b_idx] if active else val
            r0 = r_core + 2
            r1 = r0 + int(round(val * 18.0))
            rp = r0 + int(round(pk * 19.5))

            ca, sa = math.cos(ang), math.sin(ang)
            d.line((
                cx + int(round(ca * r0)),
                cy + int(round(sa * r0)),
                cx + int(round(ca * r1)),
                cy + int(round(sa * r1)),
            ), fill=1)
            if active and rp > r1 + 1:
                d.point((cx + int(round(ca * rp)), cy + int(round(sa * rp))), fill=1)

        # 右侧三频能量监视面板
        self._pill(d, 78, 3, "RING EQ")
        meters = [("BAS", bass), ("MID", mid), ("HI ", high)]
        for idx, (tag, mv) in enumerate(meters):
            yy = 19 + idx * 14
            self._h["draw_px_text"](d, 78, yy, tag, scale=1, fill=1)
            d.rectangle((98, yy + 1, 124, yy + 6), outline=1)
            fw = int(round(23.0 * min(1.0, mv if active else 0.1)))
            if fw > 0:
                d.rectangle((100, yy + 3, 99 + fw, yy + 4), fill=1)
        return im.tobytes()

    # ---------------- 25. 黑胶唱片机（旋转纹路 + 自动落针唱臂 + 歌名） ----------------
    def _render_vinyl_deck(self, state: dict) -> bytes:
        im, d = self._canvas()
        now = time.monotonic()
        bands, _peaks, bass, mid, high, active, title, scroll_px = self._sample_audio(state, now)

        # 左侧精致唱机底座
        d.rectangle((2, 2, 63, 61), outline=1)
        d.point((4, 4), fill=1)
        d.point((61, 4), fill=1)
        d.point((4, 59), fill=1)
        d.point((61, 59), fill=1)

        cx, cy = 31, 32
        d.ellipse((cx - 25, cy - 25, cx + 25, cy + 25), outline=1)
        spin_deg = int(math.degrees(self._aud_spin)) % 360
        for rr, span in ((22, 75), (18, 90), (14, 105)):
            a0 = (spin_deg + rr * 25) % 360
            d.arc((cx - rr, cy - rr, cx + rr, cy + rr), start=a0, end=a0 + span, fill=1)
            d.arc((cx - rr, cy - rr, cx + rr, cy + rr), start=(a0 + 180) % 360, end=(a0 + 180 + span) % 360, fill=1)

        # 中心实心唱片贴纸 + 主轴孔
        d.ellipse((cx - 7, cy - 7, cx + 7, cy + 7), fill=1)
        d.ellipse((cx - 2, cy - 2, cx + 2, cy + 2), fill=0)

        # 右上角精密可动唱臂（播音落在盘缘，暂停停靠外侧支架）
        px, py = 58, 9
        d.ellipse((px - 3, py - 3, px + 3, py + 3), fill=1)
        d.point((px, py), fill=0)
        arm_ang = math.radians(112.0 + 18.0 * self._arm_pos)
        ax1 = px + int(round(math.cos(arm_ang) * 28))
        ay1 = py + int(round(math.sin(arm_ang) * 28))
        d.line((px, py, ax1, ay1), fill=0)
        d.line((px - 1, py, ax1 - 1, ay1), fill=1)
        d.line((px + 1, py, ax1 + 1, ay1), fill=1)
        d.rectangle((ax1 - 2, ay1 - 1, ax1 + 2, ay1 + 2), fill=1)

        # 右侧信息与三频段节拍条（10px 舒适行距）
        self._pill(d, 68, 3, "VINYL")
        st_lbl = "SPIN" if active else "HOLD"
        self._h["draw_px_text"](d, 103, 5, st_lbl, scale=1, fill=1)
        self._draw_clipped_title(im, 68, 15, 58, title, scroll_px, fill=1)
        d.line((68, 29, 125, 29), fill=1)

        vals = [bass, mid, high] if active else [0.10, 0.08, 0.06]
        for idx, (lbl, vv) in enumerate(zip(("BAS", "MID", "HI "), vals)):
            yy = 34 + idx * 10
            self._h["draw_px_text"](d, 68, yy, lbl, scale=1, fill=1)
            bw = max(1, int(round(34.0 * min(1.0, vv))))
            d.rectangle((90, yy + 1, 125, yy + 6), outline=1)
            d.rectangle((91, yy + 2, 91 + bw, yy + 5), fill=1)
        return im.tobytes()

    # ---------------- 26. 复古磁带机（双齿轮卷带转轴 + 歌名标签） ----------------
    def _render_cassette(self, state: dict) -> bytes:
        im, d = self._canvas()
        now = time.monotonic()
        bands, _peaks, bass, mid, _high, active, title, scroll_px = self._sample_audio(state, now)

        # 磁带外壳轮廓与倒角
        d.rectangle((6, 4, 121, 59), outline=1)
        d.rectangle((8, 6, 119, 21), fill=1)
        # 上贴纸区反白展示当前歌名
        self._draw_clipped_title(im, 12, 8, 102, title, scroll_px, fill=0)

        # 中央透明观察窗
        d.rectangle((19, 24, 108, 45), outline=1)
        spool_shift = 2.0 * math.sin(now * 0.25)
        reels = ((34, 34, int(round(10 + spool_shift))), (93, 34, int(round(10 - spool_shift))))
        for rx, ry, tape_r in reels:
            d.ellipse((rx - tape_r, ry - tape_r, rx + tape_r, ry + tape_r), outline=1)
            d.ellipse((rx - 5, ry - 5, rx + 5, ry + 5), fill=0, outline=1)
            for k in range(3):
                ang = self._aud_spin + k * (2.0 * math.pi / 3.0)
                d.line((
                    rx, ry,
                    rx + int(round(math.cos(ang) * 4)),
                    ry + int(round(math.sin(ang) * 4)),
                ), fill=1)

        # 观察窗中间磁带余量视窗 & 音频律动条
        d.rectangle((48, 28, 79, 41), outline=1)
        for tx in range(52, 76, 5):
            d.line((tx, 29, tx, 31), fill=1)
        vu_h = max(2, int(round(8.0 * min(1.0, (bass + mid) * 0.7 if active else 0.15))))
        d.rectangle((50, 39 - vu_h // 2, 77, 39), fill=1)

        # 底部梯形卡榫槽 + 定位孔
        d.polygon([(26, 59), (32, 48), (95, 48), (101, 59)], outline=1)
        d.ellipse((39, 52, 43, 56), outline=1)
        d.ellipse((84, 52, 88, 56), outline=1)
        d.point((64, 54), fill=1)
        self._h["draw_px_text"](d, 10, 49, "A90", scale=1, fill=1)
        self._h["draw_px_text"](d, 103, 49, "CR" if active else "--", scale=1, fill=1)
        return im.tobytes()

    # ---------------- 27. 3D 瀑布流频谱（隐藏面遮挡透视山脊） ----------------
    def _render_spectrum_3d(self, state: dict) -> bytes:
        im, d = self._canvas()
        now = time.monotonic()
        bands, _peaks, _bass, _mid, _high, active, _title, _scroll_px = self._sample_audio(state, now)

        if now - self._wf_last_push >= 0.065:
            self._wf_last_push = now
            snap = list(bands) if active else [
                0.08 + 0.06 * math.sin(now * 2.2 + i * 0.4) for i in range(20)
            ]
            self._wf_hist.insert(0, snap)
            if len(self._wf_hist) > 9:
                self._wf_hist.pop()

        self._pill(d, 2, 2, "3D SPEC")

        # 从最远一层往前一层绘出带完整底部遮挡的频谱山脊
        slices = len(self._wf_hist)
        for si in range(slices - 1, -1, -1):
            row = self._wf_hist[si]
            x_off = 4 + si * 2.2
            y_base = 60 - si * 4.0
            w_span = 114 - si * 3.0
            step_x = w_span / 19.0
            pts: list[tuple[int, int]] = []
            for bi in range(20):
                px = int(round(x_off + bi * step_x))
                amp = row[bi] * 17.0
                py = max(14, int(round(y_base - amp)))
                pts.append((px, py))

            poly = [(pts[0][0], 63)] + pts + [(pts[-1][0], 63)]
            d.polygon(poly, fill=0)
            d.line(pts, fill=1)
        return im.tobytes()

    # ---------------- 28. 律动方块墙（16 段分格 LED + 悬浮落帽） ----------------
    def _render_matrix_eq(self, state: dict) -> bytes:
        im, d = self._canvas()
        now = time.monotonic()
        dt = min(0.2, max(0.01, now - self._meq_cap_tick))
        self._meq_cap_tick = now
        bands, _peaks, _bass, _mid, _high, active, title, scroll_px = self._sample_audio(state, now)

        self._pill(d, 2, 1, "MATRIX")
        self._draw_clipped_title(im, 46, 0, 80, title, scroll_px, fill=1)

        rows = 10
        for col in range(16):
            idx = min(19, int(col * 20 / 16))
            val = bands[idx] if active else (0.12 + 0.08 * math.sin(now * 2.5 + col * 0.5))
            lit = max(1, min(rows, int(round(val * rows))))

            if lit > self._meq_caps[col]:
                self._meq_caps[col] = float(lit)
            else:
                self._meq_caps[col] = max(float(lit), self._meq_caps[col] - dt * 5.2)

            bx = 9 + col * 7
            for k in range(lit):
                by1 = 61 - k * 4
                by0 = by1 - 2
                d.rectangle((bx, by0, bx + 4, by1), fill=1)

            cap_k = int(round(self._meq_caps[col]))
            if active and cap_k > lit and cap_k <= rows:
                cy1 = 61 - cap_k * 4
                d.line((bx, cy1 - 1, bx + 4, cy1 - 1), fill=1)
        return im.tobytes()

    # =========================================================================
    # 新增：金融行情 & 全球市场 (29 ~ 34)
    # =========================================================================
    @staticmethod
    def _fmt_fin_price(val: float, compact: bool = False) -> str:
        if val <= 0:
            return "--"
        if val >= 10000:
            return f"{val / 1000.0:.1f}K" if compact else f"{val:.0f}"
        if val >= 1000:
            return f"{val:.0f}" if compact else f"{val:.1f}"
        if val >= 100:
            return f"{val:.1f}" if compact else f"{val:.2f}"
        if val >= 20:
            return f"{val:.2f}"
        return f"{val:.3f}"

    @staticmethod
    def _fmt_fin_pct(pct: float, short: bool = False) -> str:
        sign = "+" if pct >= 0 else "-"
        if short:
            return f"{sign}{abs(pct):.1f}%"
        return f"{sign}{abs(pct):.2f}%"

    def _draw_pct_badge(self, d, x_right: int, y: int, pct: float, short: bool = False):
        txt = self._fmt_fin_pct(pct, short=short)
        tw = self._h["px_text_width"](txt, scale=1)
        if pct >= 0:
            self._h["draw_px_text"](d, x_right - tw, y, txt, scale=1, fill=1)
        else:
            d.rectangle((x_right - tw - 2, y - 1, x_right + 1, y + 7), fill=1)
            self._h["draw_px_text"](d, x_right - tw, y, txt, scale=1, fill=0)

    def _draw_spark(self, d, x0: int, y0: int, w: int, h: int, vals: list[float]):
        if not vals or len(vals) < 2:
            d.line((x0, y0 + h // 2, x0 + w - 1, y0 + h // 2), fill=1)
            return
        lo, hi = min(vals), max(vals)
        span = max(1e-6, hi - lo)
        pts = [
            (
                x0 + int(round(i * (w - 1) / max(1, len(vals) - 1))),
                y0 + h - 1 - int(round((v - lo) / span * (h - 1))),
            )
            for i, v in enumerate(vals)
        ]
        d.line(pts, fill=1)

    @staticmethod
    def _fin_closes(klines: dict, key: str, price: float, chg_pct: float) -> list[float]:
        bars = klines.get(key) or []
        if len(bars) >= 4:
            return [b["c"] for b in bars[-14:]]
        if price > 0:
            # 缺历史 K 线时（如外汇/大宗）按涨跌方向构造平滑微趋势
            prev = price / (1.0 + chg_pct / 100.0) if chg_pct != -100 else price
            return [prev + (price - prev) * (i / 6.0) + math.sin(i * 1.4) * abs(price - prev) * 0.12 for i in range(7)]
        return [1.0, 1.0]

    def _render_fin_wait(self, d, tag: str):
        self._pill(d, 2, 1, tag)
        d.line((0, 11, 127, 11), fill=1)
        self._hud_corners(d, m=3, arm=5)
        msg = "SYNCING MARKET..."
        self._h["draw_px_text"](d, (LCD_WIDTH - self._h["px_text_width"](msg)) // 2, 29, msg, scale=1, fill=1)

    @staticmethod
    def _scene_clock(state: dict, period: float, count: int, advance_on_visit: bool = False) -> tuple[int, float, int]:
        """Synchronize sub-pages / flashcard phases with carousel mode entry time."""
        n = max(1, int(count))
        per = max(1.0, float(period))
        elapsed = state.get("mode_elapsed_sec")
        if elapsed is not None:
            el = max(0.0, float(elapsed))
            step = int(el // per)
            phase = (el % per) / per
            visit = max(0, int(state.get("mode_visit_idx") or 0))
            idx = ((visit + step) % n) if advance_on_visit else (step % n)
            return idx, phase, step
        now = time.monotonic()
        step = int(now // per)
        phase = (now % per) / per
        return step % n, phase, step

    # ---------------- 29. 全球重要指数 2x2 矩阵 ----------------
    def _render_mkt_indices(self, state: dict) -> bytes:
        im, d = self._canvas()
        mkt = state.get("market") or {}
        quotes = mkt.get("quotes") or {}
        klines = mkt.get("klines") or {}
        if not quotes:
            self._render_fin_wait(d, "INDEX")
            return im.tobytes()

        pages = [
            ("CN & US", ("SSE", "CSI300", "IXIC", "SPX")),
            ("GLOBAL", ("SZSE", "HSI", "HSTECH", "DJI")),
        ]
        p_idx, _, _ = self._scene_clock(state, 7.0, len(pages), advance_on_visit=False)
        sub_lbl, keys = pages[p_idx]

        self._pill(d, 2, 1, "INDEX")
        self._h["draw_px_text"](d, 40, 2, sub_lbl, scale=1, fill=1)
        pg_s = f"{p_idx + 1}/2"
        self._h["draw_px_text"](d, 125 - self._h["px_text_width"](pg_s), 2, pg_s, scale=1, fill=1)
        d.line((0, 11, 127, 11), fill=1)
        d.line((63, 12, 63, 63), fill=1)
        d.line((0, 37, 127, 37), fill=1)

        coords = ((2, 13), (66, 13), (2, 39), (66, 39))
        for idx, k in enumerate(keys):
            cx, cy = coords[idx]
            q = quotes.get(k)
            if not q:
                self._h["draw_px_text"](d, cx + 1, cy + 2, k[:4], scale=1, fill=1)
                self._h["draw_px_text"](d, cx + 1, cy + 13, "--", scale=1, fill=1)
                continue
            lbl = str(q.get("label", k))[:4]
            price = float(q.get("price", 0.0))
            pct = float(q.get("chg_pct", 0.0))
            closes = self._fin_closes(klines, k, price, pct)

            self._h["draw_px_text"](d, cx + 1, cy + 1, lbl, scale=1, fill=1)
            self._draw_spark(d, cx + 36, cy + 1, 22, 8, closes)
            p_str = self._fmt_fin_price(price, compact=True)
            self._h["draw_px_text"](d, cx + 1, cy + 13, p_str, scale=1, fill=1)
            self._draw_pct_badge(d, cx + 60, cy + 13, pct, short=True)
        return im.tobytes()

    # ---------------- 30. 重点企业盯盘榜（美/港/A 轮组 4 行报价） ----------------
    def _render_stock_list(self, state: dict) -> bytes:
        im, d = self._canvas()
        mkt = state.get("market") or {}
        quotes = mkt.get("quotes") or {}
        klines = mkt.get("klines") or {}
        if not quotes:
            self._render_fin_wait(d, "CORP")
            return im.tobytes()

        groups = [
            ("US TECH", ("NVDA", "AAPL", "MSFT", "GOOGL")),
            ("AI & EV", ("TSLA", "AMZN", "META", "AMD")),
            ("CN & HK", ("0700", "9988", "600519", "300750")),
        ]
        g_idx, _, _ = self._scene_clock(state, 7.0, len(groups), advance_on_visit=False)
        g_name, keys = groups[g_idx]

        self._pill(d, 2, 1, "CORP")
        self._h["draw_px_text"](d, 36, 2, g_name, scale=1, fill=1)
        pg_s = f"{g_idx + 1}/3"
        self._h["draw_px_text"](d, 125 - self._h["px_text_width"](pg_s), 2, pg_s, scale=1, fill=1)
        d.line((0, 11, 127, 11), fill=1)

        for i, k in enumerate(keys):
            ry = 14 + i * 13
            q = quotes.get(k)
            lbl = str((q or {}).get("label", k))[:4]
            self._h["draw_px_text"](d, 2, ry + 1, lbl, scale=1, fill=1)
            if q:
                price = float(q.get("price", 0.0))
                pct = float(q.get("chg_pct", 0.0))
                closes = self._fin_closes(klines, k, price, pct)
                self._draw_spark(d, 30, ry + 1, 22, 8, closes)
                p_str = self._fmt_fin_price(price, compact=True)
                pw = self._h["px_text_width"](p_str, scale=1)
                self._h["draw_px_text"](d, 90 - pw, ry + 1, p_str, scale=1, fill=1)
                self._draw_pct_badge(d, 126, ry + 1, pct, short=True)
            if i < 3:
                for dx in range(2, 126, 4):
                    d.point((dx, ry + 11), fill=1)
        return im.tobytes()

    # ---------------- 31. 核心资产走势面积图（Bayer 渐变曲线 + 区间极值） ----------------
    def _render_stock_focus(self, state: dict) -> bytes:
        im, d = self._canvas()
        mkt = state.get("market") or {}
        quotes = mkt.get("quotes") or {}
        klines = mkt.get("klines") or {}
        if not quotes:
            self._render_fin_wait(d, "FOCUS")
            return im.tobytes()

        pool = [k for k in ("NVDA", "AAPL", "0700", "600519", "SSE", "IXIC", "SPX", "HSI", "TSLA") if k in quotes]
        if not pool:
            pool = list(quotes.keys())
        s_idx, _, _ = self._scene_clock(state, 7.5, len(pool), advance_on_visit=True)
        sym = pool[s_idx]
        q = quotes[sym]
        price = float(q.get("price", 0.0))
        pct = float(q.get("chg_pct", 0.0))
        lbl = str(q.get("label", sym))[:5]

        self._pill(d, 2, 1, lbl)
        p_str = self._fmt_fin_price(price, compact=False)
        self._h["draw_px_text"](d, 40, 2, p_str, scale=1, fill=1)
        self._draw_pct_badge(d, 126, 2, pct, short=False)
        d.line((0, 12, 127, 12), fill=1)

        bars = klines.get(sym) or []
        if len(bars) >= 4:
            vals = [b["c"] for b in bars]
            hi_v = max(b["h"] for b in bars)
            lo_v = min(b["l"] for b in bars)
        else:
            vals = self._fin_closes(klines, sym, price, pct)
            hi_v, lo_v = max(vals), min(vals)
        span = max(1e-6, hi_v - lo_v)

        pts = []
        n = len(vals)
        for i, v in enumerate(vals):
            px = 4 + int(round(i * 119.0 / max(1, n - 1)))
            py = 51 - int(round((v - lo_v) / span * 34.0))
            pts.append((px, max(15, min(51, py))))

        # 首日基准虚线 & 逐列 Bayer 4x4 面积渐变填充
        ref_y = pts[0][1]
        for dx in range(4, 124, 4):
            d.point((dx, ref_y), fill=1)
        px_buf = im.load()
        for seg in range(len(pts) - 1):
            x0, y0 = pts[seg]
            x1, y1 = pts[seg + 1]
            dx_span = max(1, x1 - x0)
            for xx in range(x0, x1 + 1):
                t = (xx - x0) / dx_span
                yy_top = int(round(y0 + (y1 - y0) * t))
                for yy in range(yy_top + 1, 53):
                    lvl = max(0.08, 0.72 * (1.0 - (yy - yy_top) / max(1.0, (53 - yy_top))))
                    if _dither_on(xx, yy, lvl):
                        px_buf[xx, yy] = 1

        d.line(pts, fill=1)
        lx, ly = pts[-1]
        d.ellipse((lx - 2, ly - 2, lx + 2, ly + 2), fill=1)
        d.line((0, 54, 127, 54), fill=1)

        bot = f"H:{self._fmt_fin_price(hi_v, True)} L:{self._fmt_fin_price(lo_v, True)}"
        self._h["draw_px_text"](d, 2, 56, bot, scale=1, fill=1)
        rnk = "18D"
        self._h["draw_px_text"](d, 126 - self._h["px_text_width"](rnk), 56, rnk, scale=1, fill=1)
        return im.tobytes()

    # ---------------- 32. 专业 K 线蜡烛图 + MA5 + 成交量 ----------------
    def _render_kline_chart(self, state: dict) -> bytes:
        im, d = self._canvas()
        mkt = state.get("market") or {}
        quotes = mkt.get("quotes") or {}
        klines = mkt.get("klines") or {}
        avail = [k for k in ("SSE", "IXIC", "SPX", "HSI", "NVDA", "AAPL", "0700", "600519", "TSLA") if k in klines]
        if not avail:
            avail = list(klines.keys())
        if not avail:
            self._render_fin_wait(d, "KLINE")
            return im.tobytes()

        k_idx, _, _ = self._scene_clock(state, 8.0, len(avail), advance_on_visit=True)
        sym = avail[k_idx]
        bars = klines[sym][-18:]
        q = quotes.get(sym) or {}
        lbl = str(q.get("label", sym))[:5]
        price = float(q.get("price") or bars[-1]["c"])
        pct = float(q.get("chg_pct", 0.0))

        self._pill(d, 2, 1, lbl)
        self._h["draw_px_text"](d, 40, 2, self._fmt_fin_price(price, False), scale=1, fill=1)
        self._draw_pct_badge(d, 126, 2, pct, short=True)
        d.line((0, 11, 127, 11), fill=1)

        hi_all = max(b["h"] for b in bars)
        lo_all = min(b["l"] for b in bars)
        span = max(1e-6, hi_all - lo_all)
        v_max = max(1.0, max(b["v"] for b in bars))

        def py(v: float) -> int:
            return 48 - int(round((v - lo_all) / span * 33.0))

        ma_pts = []
        closes = [b["c"] for b in bars]
        for i, b in enumerate(bars):
            cx = 5 + i * 7
            if cx >= 125:
                break
            yh, yl = py(b["h"]), py(b["l"])
            yo, yc = py(b["o"]), py(b["c"])
            d.line((cx, yh, cx, yl), fill=1)
            yt, yb = min(yo, yc), max(yo, yc)
            if yb == yt:
                yb += 1
            if b["c"] >= b["o"]:
                d.rectangle((cx - 2, yt, cx + 2, yb), fill=0, outline=1)
            else:
                d.rectangle((cx - 2, yt, cx + 2, yb), fill=1)

            vh = max(2, int(round((b["v"] / v_max) * 11.0)))
            d.rectangle((cx - 1, 62 - vh, cx + 1, 62), fill=1)

            win = closes[max(0, i - 4): i + 1]
            ma_pts.append((cx, py(sum(win) / len(win))))

        d.line((0, 50, 127, 50), fill=1)
        for mx, my in ma_pts[::2]:
            d.point((mx, max(13, min(48, my))), fill=1)
        return im.tobytes()

    # ---------------- 33. 汇率 / 黄金 / 加密 跨市场宏观看板 ----------------
    def _render_macro_assets(self, state: dict) -> bytes:
        im, d = self._canvas()
        mkt = state.get("market") or {}
        quotes = mkt.get("quotes") or {}
        klines = mkt.get("klines") or {}
        if not quotes:
            self._render_fin_wait(d, "MACRO")
            return im.tobytes()

        pages = [
            ("FX & GOLD", ("CNH", "GOLD", "BTC")),
            ("COMM & ETH", ("ETH", "OIL", "EUR")),
        ]
        p_idx, _, _ = self._scene_clock(state, 7.0, len(pages), advance_on_visit=False)
        sub_lbl, keys = pages[p_idx]

        self._pill(d, 2, 1, "MACRO")
        self._h["draw_px_text"](d, 40, 2, sub_lbl, scale=1, fill=1)
        pg_s = f"{p_idx + 1}/2"
        self._h["draw_px_text"](d, 125 - self._h["px_text_width"](pg_s), 2, pg_s, scale=1, fill=1)
        d.line((0, 11, 127, 11), fill=1)

        for idx, k in enumerate(keys):
            yy = 15 + idx * 17
            q = quotes.get(k)
            d.rectangle((2, yy, 29, yy + 11), outline=1)
            self._h["draw_px_text"](d, 5, yy + 2, k[:4], scale=1, fill=1)
            if q:
                price = float(q.get("price", 0.0))
                pct = float(q.get("chg_pct", 0.0))
                p_str = self._fmt_fin_price(price, compact=True)
                self._h["draw_px_text"](d, 34, yy + 2, p_str, scale=1, fill=1)
                self._draw_spark(d, 68, yy + 1, 20, 9, self._fin_closes(klines, k, price, pct))
                self._draw_pct_badge(d, 126, yy + 2, pct, short=False)
            else:
                self._h["draw_px_text"](d, 34, yy + 2, "--", scale=1, fill=1)
            if idx < 2:
                for dx in range(2, 126, 3):
                    d.point((dx, yy + 14), fill=1)
        return im.tobytes()

    # ---------------- 34. 华尔街焦点大字 + 全市场水平滚动跑马灯 ----------------
    def _render_ticker_tape(self, state: dict) -> bytes:
        im, d = self._canvas()
        mkt = state.get("market") or {}
        quotes = mkt.get("quotes") or {}
        if not quotes:
            self._render_fin_wait(d, "TAPE")
            return im.tobytes()

        now = time.monotonic()
        keys = list(quotes.keys())
        h_idx, _, _ = self._scene_clock(state, 5.0, len(keys), advance_on_visit=True)
        hero_k = keys[h_idx]
        hq = quotes[hero_k]
        lbl = str(hq.get("label", hero_k))[:5]
        fname = str(hq.get("name", hero_k))[:14]
        price = float(hq.get("price", 0.0))
        pct = float(hq.get("chg_pct", 0.0))

        self._pill(d, 2, 2, lbl)
        self._h["draw_px_text"](d, 40, 3, fname, scale=1, fill=1)

        p_str = self._fmt_fin_price(price, compact=(price >= 10000))
        self._h["draw_px_text"](d, 3, 17, p_str, scale=2, fill=1)
        pct_str = self._fmt_fin_pct(pct, short=False)
        pw = self._h["px_text_width"](pct_str, scale=1)
        bx0 = max(84, 124 - pw - 6)
        d.rectangle((bx0, 17, 125, 31), fill=(1 if pct < 0 else 0), outline=1)
        self._h["draw_px_text"](d, bx0 + 3, 21, pct_str, scale=1, fill=(0 if pct < 0 else 1))

        # 底部反白水平无缝滚动行情带
        d.rectangle((0, 44, 127, 63), fill=1)
        parts = []
        for k in keys:
            q = quotes[k]
            parts.append(f"{q.get('label', k)} {self._fmt_fin_price(q['price'], True)} {self._fmt_fin_pct(q['chg_pct'], True)}")
        tape_line1 = "   ".join(parts[: max(1, len(parts) // 2)]) + "   "
        tape_line2 = "   ".join(parts[max(1, len(parts) // 2):]) + "   "
        for line_i, t_str in enumerate((tape_line1, tape_line2)):
            tw = max(1, self._h["px_text_width"](t_str, scale=1))
            spd = 22.0 if line_i == 0 else 16.0
            off = int(now * spd) % tw
            yy = 47 + line_i * 8
            self._h["draw_px_text"](d, 2 - off, yy, t_str, scale=1, fill=0)
            self._h["draw_px_text"](d, 2 - off + tw, yy, t_str, scale=1, fill=0)
        return im.tobytes()

    # =========================================================================
    # 新增：英语六级词汇记忆 & 动态更新词库 (35 ~ 40)
    # =========================================================================
    _CET6_FALLBACK_WORDS = (
        ("ABUNDANT", "ADJ.", "丰富的"),
        ("ACCELERATE", "V.", "加速"),
        ("ACCOMPLISH", "V.", "实现"),
        ("ADVOCATE", "V.", "提倡"),
        ("ALLEVIATE", "V.", "缓解"),
        ("AMBIGUOUS", "ADJ.", "模糊的"),
        ("CRUCIAL", "ADJ.", "关键的"),
        ("ELIGIBLE", "ADJ.", "合格的"),
        ("EMPIRICAL", "ADJ.", "经验的"),
        ("FEASIBLE", "ADJ.", "可行的"),
        ("PARADIGM", "N.", "范式"),
        ("RESILIENT", "ADJ.", "有韧性的"),
    )

    _CET6_FALLBACK_PHRASES = (
        ("RISK ASSESSMENT", "风险估计"),
        ("ABSOLUTELY NECESSARY", "绝对必要"),
        ("ABSTRACT THINKING", "抽象思维"),
        ("TAKE INTO ACCOUNT", "考虑到"),
        ("IN THE LONG RUN", "从长远来看"),
        ("BRIDGE THE GAP", "弥合鸿沟"),
    )

    _ROOT_DECK = (
        ("SPEC", "看", (("IN-SPECT", "检查"), ("PRO-SPECT", "前景"))),
        ("DUCT", "引导", (("IN-DUCT", "归纳"), ("CON-DUCT", "传导"))),
        ("PORT", "携带", (("EX-PORT", "导出"), ("TRANS-PORT", "传输"))),
        ("TRACT", "拉引", (("EX-TRACT", "提取"), ("ABS-TRACT", "摘要"))),
        ("MIT", "发送", (("TRANS-MIT", "传送"), ("SUB-MIT", "提交"))),
        ("VERT", "转向", (("CON-VERT", "转换"), ("IN-VERT", "倒置"))),
        ("STRUCT", "建造", (("CON-STRUCT", "构建"), ("OB-STRUCT", "阻碍"))),
        ("FORM", "形状", (("TRANS-FORM", "变换"), ("RE-FORM", "重构"))),
        ("PRESS", "按压", (("COM-PRESS", "压缩"), ("SUP-PRESS", "抑制"))),
        ("GEN", "产生", (("GEN-ERATE", "生成"), ("GEN-UINE", "真实"))),
    )

    _PAIR_DECK = (
        ("AFFECT", "V. 影响", "EFFECT", "N. 结果"),
        ("DISCREET", "谨慎的", "DISCRETE", "离散的"),
        ("COMPLEMENT", "V. 互补", "COMPLIMENT", "N. 赞美"),
        ("IMPLY", "V. 暗示", "INFER", "V. 推断"),
        ("PRINCIPAL", "主要的", "PRINCIPLE", "N. 原则"),
        ("ELICIT", "V. 引出", "ILLICIT", "非法的"),
        ("ADAPT", "V. 适应", "ADOPT", "V. 采纳"),
        ("STATIONARY", "静止的", "STATIONERY", "N. 文具"),
        ("ENSURE", "V. 确保", "INSURE", "V. 投保"),
        ("PRECIOUS", "珍贵的", "PREVIOUS", "先前的"),
        ("PRECISION", "N. 精度", "DECISION", "N. 决定"),
        ("OPTICAL", "光学的", "OPTIMAL", "最优的"),
    )

    _CET6_REMOTE_URL = (
        "https://cdn.jsdelivr.net/gh/KyleBing/english-vocabulary@master/json/4-CET6-%E9%A1%BA%E5%BA%8F.json"
    )

    @staticmethod
    def _clean_cet6_zh(txt: str, max_len: int = 8) -> str:
        s = re.sub(r"^(\[[^\]]*\]|\(?[a-z]{1,4}\.\)?\s*)", "", (txt or "").strip(), flags=re.I)
        s = re.split(r"[;；,，(（/]", s)[0].strip()
        if not s or len(s) > max_len:
            return ""
        if not any("\u4e00" <= ch <= "\u9fff" for ch in s):
            return ""
        return s

    def _load_cet6_bank(self, force: bool = False):
        """加载并按今日日期重排六级词库；若超过 7 天未更新则在后台静默同步上游词库。"""
        today = datetime.now().strftime("%Y-%m-%d")
        try:
            mtime = os.path.getmtime(self._cet6_path)
        except OSError:
            mtime = 0.0

        if not force and mtime == self._cet6_mtime and today == self._cet6_day_key and self._cet6_words:
            return

        words = list(self._CET6_FALLBACK_WORDS)
        phrases = list(self._CET6_FALLBACK_PHRASES)
        updated_at = ""
        if mtime > 0.0:
            try:
                with open(self._cet6_path, "r", encoding="utf-8") as f:
                    payload = json.load(f)
                raw_w = payload.get("words") or []
                raw_p = payload.get("phrases") or []
                updated_at = str(payload.get("updated_at") or "")
                parsed_w = [
                    (str(x["w"]).upper(), str(x.get("p", "")), str(x["z"]))
                    for x in raw_w if isinstance(x, dict) and x.get("w") and x.get("z")
                ]
                parsed_p = [
                    (str(x["e"]).upper(), str(x["z"]))
                    for x in raw_p if isinstance(x, dict) and x.get("e") and x.get("z")
                ]
                if parsed_w:
                    words = parsed_w
                if parsed_p:
                    phrases = parsed_p
            except Exception:
                pass

        # 按“今日日期”做稳定乱序洗牌：每天睁眼都会看到一批全新顺序的六级词，不枯燥不重复
        rng = random.Random(f"cet6-{today}-{len(words)}")
        rng.shuffle(words)
        rng.shuffle(phrases)

        self._cet6_words = words
        self._cet6_brief_words = [
            it for it in words if len(it[0]) <= 9 and len(it[2]) <= 4
        ] or words
        self._cet6_phrases = phrases
        self._cet6_mtime = mtime
        self._cet6_day_key = today

        # 超过 7 天未同步或词库缺失时，后台静默拉取最新开源六级词库
        need_sync = (mtime <= 0.0)
        if updated_at:
            try:
                age_days = (datetime.now() - datetime.strptime(updated_at, "%Y-%m-%d")).days
                need_sync = age_days >= 7
            except Exception:
                need_sync = True
        if need_sync and not self._cet6_syncing:
            self._cet6_syncing = True
            threading.Thread(target=self._sync_cet6_remote, name="CET6SyncWorker", daemon=True).start()

    def _sync_cet6_remote(self):
        try:
            import requests
            r = requests.get(self._CET6_REMOTE_URL, timeout=10)
            if r.status_code != 200:
                return
            raw = r.json()
            words, phrases = [], []
            seen_w, seen_p = set(), set()
            for item in raw:
                w = str(item.get("word", "")).strip()
                if not re.fullmatch(r"[A-Za-z]{4,11}", w):
                    continue
                w_up = w.upper()
                trs = item.get("translations") or []
                if not trs:
                    continue
                pos = str(trs[0].get("type", "")).strip().upper()
                zh = self._clean_cet6_zh(str(trs[0].get("translation", "")), max_len=8)
                if not zh or w_up in seen_w:
                    continue
                seen_w.add(w_up)
                words.append({"w": w_up, "p": f"{pos}." if pos else "", "z": zh})
                for ph in (item.get("phrases") or [])[:2]:
                    ptxt = str(ph.get("phrase", "")).strip()
                    pzh = self._clean_cet6_zh(str(ph.get("translation", "")), max_len=9)
                    if re.fullmatch(r"[A-Za-z ]{6,20}", ptxt) and len(pzh) >= 2:
                        pup = re.sub(r"\s+", " ", ptxt.upper())
                        if pup not in seen_p:
                            seen_p.add(pup)
                            phrases.append({"e": pup, "z": pzh})
            if len(words) >= 200:
                data = {
                    "source": "CET-6 Core Bank (auto-rotates daily)",
                    "updated_at": datetime.now().strftime("%Y-%m-%d"),
                    "words": words,
                    "phrases": phrases[:2000],
                }
                with open(self._cet6_path, "w", encoding="utf-8") as f:
                    json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
                self._load_cet6_bank(force=True)
        except Exception:
            pass
        finally:
            self._cet6_syncing = False

    def reload_cet6_if_needed(self) -> bool:
        """打开中控台时触发，按需重载用户改写或刚同步的六级词库。"""
        prev = self._cet6_mtime
        self._load_cet6_bank(force=False)
        return self._cet6_mtime != prev

    @staticmethod
    def _measure_cjk(text: str) -> int:
        if not text:
            return 0
        tmp = Image.new("L", (max(32, len(text) * 14 + 8), 15), 0)
        td = ImageDraw.Draw(tmp)
        td.fontmode = "1"
        td.text((0, 0), text, font=_EXTRA_CJK_12, fill=255)
        bbox = tmp.getbbox()
        return bbox[2] if bbox else len(text) * 12

    @staticmethod
    def _draw_cjk_clipped(im: Image.Image, x: int, y: int, max_w: int, text: str, fill: int = 1):
        """在 (x, y) 起 max_w 宽度内绘制 Crisp 12px 宋体二值中英混排短语，不超出边界。"""
        if not text:
            return
        tmp = Image.new("L", (max(32, max_w + 16), 15), 0)
        td = ImageDraw.Draw(tmp)
        td.fontmode = "1"
        td.text((0, 0), text, font=_EXTRA_CJK_12, fill=255)
        tpx = tmp.load()
        opx = im.load()
        lim_x = min(max_w, LCD_WIDTH - x)
        lim_y = min(14, LCD_HEIGHT - y)
        for yy in range(max(0, lim_y)):
            for xx in range(max(0, lim_x)):
                if tpx[xx, yy] > 128:
                    opx[x + xx, y + yy] = fill

    def _wrap_px_lines(self, text: str, max_w: int, scale: int = 1) -> list[str]:
        words = (text or "").split()
        lines: list[str] = []
        cur = ""
        for w in words:
            cand = f"{cur} {w}".strip() if cur else w
            if self._h["px_text_width"](cand, scale=scale) <= max_w:
                cur = cand
            else:
                if cur:
                    lines.append(cur)
                cur = w
        if cur:
            lines.append(cur)
        return lines

    # ---------------- 35. 六级单词卡（极简高留白：先大字回忆，后翻面释义） ----------------
    def _render_vocab_card(self, state: dict) -> bytes:
        im, d = self._canvas()
        words = self._cet6_words or list(self._CET6_FALLBACK_WORDS)
        idx, phase, _ = self._scene_clock(state, 9.0, len(words), advance_on_visit=True)
        word, pos, zh = words[idx]

        if phase < 0.42:
            # 正面回忆态：大片留白 + 居中大号英文 + 极简词性尾注
            w2 = self._h["px_text_width"](word, scale=2)
            if w2 <= 120:
                self._h["draw_px_text"](d, (LCD_WIDTH - w2) // 2, 16, word, scale=2, fill=1)
            else:
                w1 = self._h["px_text_width"](word, scale=1)
                self._h["draw_px_text"](d, max(4, (LCD_WIDTH - w1) // 2), 21, word, scale=1, fill=1)

            sub = f"{pos}   CET-6".strip()
            sw = self._h["px_text_width"](sub, scale=1)
            self._h["draw_px_text"](d, (LCD_WIDTH - sw) // 2, 43, sub, scale=1, fill=1)
        else:
            # 翻面释义态：极简双区排版（上英文+词性，下居中 12px 清晰释义）
            self._h["draw_px_text"](d, 8, 12, word, scale=1, fill=1)
            if pos:
                pw = self._h["px_text_width"](pos, scale=1)
                self._h["draw_px_text"](d, 120 - pw, 12, pos, scale=1, fill=1)

            zw = min(116, self._measure_cjk(zh))
            self._draw_cjk_clipped(im, max(6, (LCD_WIDTH - zw) // 2), 34, 116, zh, fill=1)

        # 底部中心极小进度微线，克制不抢视觉
        d.line((50, 61, 50 + int(round(28 * phase)), 61), fill=1)
        return im.tobytes()

    # ---------------- 36. 六级三词速记（一屏 3 词，19px 舒适行距） ----------------
    def _render_vocab_brief(self, state: dict) -> bytes:
        im, d = self._canvas()
        words = getattr(self, "_cet6_brief_words", None) or self._cet6_words or list(self._CET6_FALLBACK_WORDS)
        base_idx, _, _ = self._scene_clock(state, 10.0, max(1, (len(words) + 2) // 3), advance_on_visit=True)
        base = (base_idx * 3) % len(words)

        for row_i in range(3):
            w, _pos, zh = words[(base + row_i) % len(words)]
            yy = 8 + row_i * 19
            self._h["draw_px_text"](d, 6, yy + 2, w, scale=1, fill=1)
            zw = min(52, self._measure_cjk(zh))
            self._draw_cjk_clipped(im, 122 - zw, yy, 52, zh, fill=1)
        return im.tobytes()

    # ---------------- 37. 六级拼写填空（中文居上 -> 缺字自测 -> 胶囊揭晓） ----------------
    def _render_spelling_quiz(self, state: dict) -> bytes:
        im, d = self._canvas()
        words = self._cet6_words or list(self._CET6_FALLBACK_WORDS)
        idx, phase, _ = self._scene_clock(state, 9.0, len(words), advance_on_visit=True)
        word, _pos, zh = words[idx]

        zw = min(116, self._measure_cjk(zh))
        self._draw_cjk_clipped(im, max(6, (LCD_WIDTH - zw) // 2), 14, 116, zh, fill=1)

        masked = [
            ch if (ci == 0 or ci == len(word) - 1 or ci % 3 == 0) else "_"
            for ci, ch in enumerate(word)
        ]
        disp = "".join(masked) if phase < 0.52 else word
        tw = self._h["px_text_width"](disp, scale=1)

        if phase < 0.52:
            self._h["draw_px_text"](d, max(4, (LCD_WIDTH - tw) // 2), 38, disp, scale=1, fill=1)
        else:
            pad = 8
            bx0 = max(6, (LCD_WIDTH - tw) // 2 - pad)
            bx1 = min(121, (LCD_WIDTH + tw) // 2 + pad)
            d.rectangle((bx0, 33, bx1, 49), fill=1)
            self._h["draw_px_text"](d, (LCD_WIDTH - tw) // 2, 38, disp, scale=1, fill=0)

        d.line((50, 61, 50 + int(round(28 * phase)), 61), fill=1)
        return im.tobytes()

    # ---------------- 38. 六级词组卡（上下大留白居中对照） ----------------
    def _render_collocation(self, state: dict) -> bytes:
        im, d = self._canvas()
        phrases = self._cet6_phrases or list(self._CET6_FALLBACK_PHRASES)
        idx, _, _ = self._scene_clock(state, 8.0, len(phrases), advance_on_visit=True)
        phrase, zh = phrases[idx]

        lines = self._wrap_px_lines(phrase, 116, scale=1)[:2]
        y0 = 15 if len(lines) == 1 else 10
        for li, ln in enumerate(lines):
            lw = self._h["px_text_width"](ln, scale=1)
            self._h["draw_px_text"](d, max(4, (LCD_WIDTH - lw) // 2), y0 + li * 11, ln, scale=1, fill=1)

        zw = min(116, self._measure_cjk(zh))
        self._draw_cjk_clipped(im, max(6, (LCD_WIDTH - zw) // 2), 40, 116, zh, fill=1)
        return im.tobytes()

    # ---------------- 39. 六级易混辨（两行舒适对比，绝不拥挤） ----------------
    def _render_confusable_pair(self, state: dict) -> bytes:
        im, d = self._canvas()
        idx, _, _ = self._scene_clock(state, 8.5, len(self._PAIR_DECK), advance_on_visit=True)
        wa, za, wb, zb = self._PAIR_DECK[idx]

        # 第一行：实心小点 + 词 A + 右对齐释义
        d.ellipse((7, 17, 11, 21), fill=1)
        self._h["draw_px_text"](d, 16, 16, wa, scale=1, fill=1)
        zw_a = min(56, self._measure_cjk(za))
        self._draw_cjk_clipped(im, 121 - zw_a, 14, 56, za, fill=1)

        # 第二行：空心小点 + 词 B + 右对齐释义
        d.ellipse((7, 42, 11, 46), outline=1)
        self._h["draw_px_text"](d, 16, 41, wb, scale=1, fill=1)
        zw_b = min(56, self._measure_cjk(zb))
        self._draw_cjk_clipped(im, 121 - zw_b, 39, 56, zb, fill=1)
        return im.tobytes()

    # ---------------- 40. 六级词根记（双枝疏朗派生） ----------------
    def _render_root_affix(self, state: dict) -> bytes:
        im, d = self._canvas()
        idx, _, _ = self._scene_clock(state, 9.0, len(self._ROOT_DECK), advance_on_visit=True)
        root, root_zh, branches = self._ROOT_DECK[idx]

        nx = self._pill(d, 6, 5, root)
        self._draw_cjk_clipped(im, nx + 6, 4, 48, root_zh, fill=1)

        for bi, (w_part, w_zh) in enumerate(branches[:2]):
            yy = 27 + bi * 19
            d.point((10, yy + 3), fill=1)
            d.point((11, yy + 3), fill=1)
            self._h["draw_px_text"](d, 16, yy, w_part, scale=1, fill=1)
            zw = min(40, self._measure_cjk(w_zh))
            self._draw_cjk_clipped(im, 121 - zw, yy - 2, 40, w_zh, fill=1)
        return im.tobytes()
