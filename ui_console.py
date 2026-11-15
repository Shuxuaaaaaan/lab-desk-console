from PyQt6.QtCore import Qt, pyqtSignal, QPropertyAnimation, QEasingCurve
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QLineEdit, QStackedWidget, QFrame, QApplication, QCheckBox, QScrollArea
)

from ui_components import (
    DARK_STYLE, CardContainer, SwitchToggle, ModernSlider
)


class ConsoleFlyout(QWidget):
    """
    320px 极简工位中控台悬浮窗
    - 模块：1. 屏幕挂灯 | 2. 128×64 点阵屏幕 | 3. 定时提醒（可调时长 / 暂停继续 / 重置）
    - 支持任意拖拽、淡入淡出动画、右上角设置切换与关闭按钮
    """

    light_power_changed = pyqtSignal(bool)
    light_brightness_changed = pyqtSignal(int)
    light_temp_changed = pyqtSignal(int)
    light_scene_selected = pyqtSignal(int, int)

    lcd_power_changed = pyqtSignal(bool)
    lcd_brightness_changed = pyqtSignal(int)
    lcd_mode_selected = pyqtSignal(str)

    pomodoro_toggled = pyqtSignal()
    pomodoro_reset = pyqtSignal()
    pomodoro_focus_delta = pyqtSignal(int)
    pomodoro_break_delta = pyqtSignal(int)
    sedentary_delta = pyqtSignal(int)
    water_drunk = pyqtSignal()

    settings_saved = pyqtSignal(dict)

    def __init__(self, config_manager, parent=None):
        super().__init__(parent)
        self.cfg = config_manager
        self._drag_pos = None
        self._user_moved = False
        self._lcd_mode_buttons = {}

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.Tool |
            Qt.WindowType.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setFixedWidth(320)
        self.setStyleSheet(DARK_STYLE)

        self._anim = QPropertyAnimation(self, b"windowOpacity", self)
        self._anim.setDuration(160)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)

        self._init_ui()
        self._load_config_to_ui()

    # ================= 随意拖拽移动窗口 =================
    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event):
        if event.buttons() == Qt.MouseButton.LeftButton and self._drag_pos is not None:
            self._user_moved = True
            self.move(event.globalPosition().toPoint() - self._drag_pos)
            event.accept()

    def mouseReleaseEvent(self, event):
        self._drag_pos = None
        event.accept()

    def _init_ui(self):
        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(6, 6, 6, 6)

        self.container = QWidget(self)
        self.container.setObjectName("FlyoutContainer")
        self.container.setStyleSheet("""
            QWidget#FlyoutContainer {
                background-color: #101216;
                border: 1px solid rgba(255, 255, 255, 0.12);
                border-radius: 16px;
            }
        """)

        container_layout = QVBoxLayout(self.container)
        container_layout.setContentsMargins(12, 10, 12, 12)
        container_layout.setSpacing(8)

        # ================= 1. 顶部 Header =================
        header_layout = QHBoxLayout()
        header_layout.setContentsMargins(2, 2, 2, 2)

        title_lbl = QLabel("工位中控台")
        title_lbl.setStyleSheet("color: #f1f5f9; font-size: 13px; font-weight: 600;")
        header_layout.addWidget(title_lbl)
        header_layout.addStretch()

        btn_box = QHBoxLayout()
        btn_box.setSpacing(6)

        self.btn_gear = QPushButton("⚙")
        self.btn_gear.setProperty("class", "icon-btn")
        self.btn_gear.setFixedSize(26, 26)
        self.btn_gear.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_gear.setToolTip("设置")
        self.btn_gear.clicked.connect(self._toggle_view)

        self.btn_close = QPushButton("✕")
        self.btn_close.setProperty("class", "icon-btn")
        self.btn_close.setFixedSize(26, 26)
        self.btn_close.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_close.setToolTip("关闭面板 (可在托盘重新打开)")
        self.btn_close.clicked.connect(self.smooth_hide)

        btn_box.addWidget(self.btn_gear)
        btn_box.addWidget(self.btn_close)
        header_layout.addLayout(btn_box)

        container_layout.addLayout(header_layout)

        # ================= 2. 页面堆栈容器 =================
        self.stack = QStackedWidget(self)
        self.main_view = self._build_main_view()
        self.settings_view = self._build_settings_view()

        self.stack.addWidget(self.main_view)
        self.stack.addWidget(self.settings_view)
        self.stack.setCurrentIndex(0)

        container_layout.addWidget(self.stack)
        root_layout.addWidget(self.container)

    # ================= 主控制面板 =================
    def _build_main_view(self) -> QWidget:
        view = QWidget()
        layout = QVBoxLayout(view)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        # ---- 卡片 1: 屏幕挂灯 ----
        card_light = CardContainer()
        c1_layout = QVBoxLayout(card_light)
        c1_layout.setContentsMargins(10, 8, 10, 8)
        c1_layout.setSpacing(6)

        c1_header = QHBoxLayout()
        lbl_light_title = QLabel("屏幕挂灯")
        lbl_light_title.setStyleSheet("font-size: 12px; font-weight: 600; color: #f8fafc;")
        self.light_switch = SwitchToggle(checked=True)
        self.light_switch.toggled.connect(self.light_power_changed.emit)

        c1_header.addWidget(lbl_light_title)
        c1_header.addStretch()
        c1_header.addWidget(self.light_switch)
        c1_layout.addLayout(c1_header)

        # 亮度行
        bri_box = QVBoxLayout()
        bri_box.setSpacing(2)
        bri_title_box = QHBoxLayout()
        lbl_bri = QLabel("亮度")
        lbl_bri.setStyleSheet("font-size: 11px; color: #94a3b8;")
        self.lbl_bri_val = QLabel("85%")
        self.lbl_bri_val.setStyleSheet("font-size: 11px; font-family: Consolas, monospace; color: #cbd5e1;")
        bri_title_box.addWidget(lbl_bri)
        bri_title_box.addStretch()
        bri_title_box.addWidget(self.lbl_bri_val)

        self.slider_bri = ModernSlider(1, 100, step=1, is_temp=False)
        self.slider_bri.setValue(85)
        self.slider_bri.valueChanged.connect(self._on_bri_slider)

        bri_box.addLayout(bri_title_box)
        bri_box.addWidget(self.slider_bri)
        c1_layout.addLayout(bri_box)

        # 色温行 (100K 步进)
        temp_box = QVBoxLayout()
        temp_box.setSpacing(2)
        temp_title_box = QHBoxLayout()
        lbl_temp = QLabel("色温")
        lbl_temp.setStyleSheet("font-size: 11px; color: #94a3b8;")
        self.lbl_temp_val = QLabel("5000K")
        self.lbl_temp_val.setStyleSheet("font-size: 11px; font-family: Consolas, monospace; color: #cbd5e1;")
        temp_title_box.addWidget(lbl_temp)
        temp_title_box.addStretch()
        temp_title_box.addWidget(self.lbl_temp_val)

        self.slider_temp = ModernSlider(2700, 6500, step=100, is_temp=True)
        self.slider_temp.setValue(5000)
        self.slider_temp.valueChanged.connect(self._on_temp_slider)

        temp_box.addLayout(temp_title_box)
        temp_box.addWidget(self.slider_temp)
        c1_layout.addLayout(temp_box)

        # 四大预设按钮
        preset_box = QHBoxLayout()
        preset_box.setSpacing(5)
        presets = [("工作", 85, 5000), ("学习", 100, 4000), ("娱乐", 30, 3000), ("休息", 15, 2700)]
        for label, b, t in presets:
            btn = QPushButton(label)
            btn.setProperty("class", "scene-btn")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _, bri=b, tmp=t: self._apply_preset(bri, tmp))
            preset_box.addWidget(btn)
        c1_layout.addLayout(preset_box)

        layout.addWidget(card_light)

        # ---- 卡片 2: 128×64 点阵屏幕 ----
        card_lcd = CardContainer()
        c2_layout = QVBoxLayout(card_lcd)
        c2_layout.setContentsMargins(10, 8, 10, 8)
        c2_layout.setSpacing(6)

        c2_header = QHBoxLayout()
        c2_header.setSpacing(6)
        lbl_lcd_title = QLabel("点阵屏幕")
        lbl_lcd_title.setStyleSheet("font-size: 12px; font-weight: 600; color: #f8fafc;")

        self.lbl_lcd_status = QLabel("未连接")
        self.lbl_lcd_status.setStyleSheet("font-size: 10px; color: #64748b;")

        self.lcd_switch = SwitchToggle(checked=True)
        self.lcd_switch.setToolTip("启用/断开点阵屏串口（断开可释放串口给上位机）")
        self.lcd_switch.toggled.connect(self.lcd_power_changed.emit)

        c2_header.addWidget(lbl_lcd_title)
        c2_header.addWidget(self.lbl_lcd_status)
        c2_header.addStretch()
        c2_header.addWidget(self.lcd_switch)
        c2_layout.addLayout(c2_header)

        # 背光调节行
        lcd_bri_box = QVBoxLayout()
        lcd_bri_box.setSpacing(2)
        lcd_bri_title = QHBoxLayout()
        lbl_lcd_bri = QLabel("背光")
        lbl_lcd_bri.setStyleSheet("font-size: 11px; color: #94a3b8;")
        self.lbl_lcd_bri_val = QLabel("80%")
        self.lbl_lcd_bri_val.setStyleSheet("font-size: 11px; font-family: Consolas, monospace; color: #cbd5e1;")
        lcd_bri_title.addWidget(lbl_lcd_bri)
        lcd_bri_title.addStretch()
        lcd_bri_title.addWidget(self.lbl_lcd_bri_val)

        self.slider_lcd_bri = ModernSlider(0, 100, step=1, is_temp=False)
        self.slider_lcd_bri.setValue(80)
        self.slider_lcd_bri.valueChanged.connect(self._on_lcd_bri_slider)

        lcd_bri_box.addLayout(lcd_bri_title)
        lcd_bri_box.addWidget(self.slider_lcd_bri)
        c2_layout.addLayout(lcd_bri_box)

        # 点阵屏显示模式切换按钮
        mode_row = QHBoxLayout()
        mode_row.setSpacing(5)
        lcd_modes = [
            ("时钟", "clock"),
            ("状态", "stats"),
            ("番茄", "pomo"),
            ("息屏", "off"),
        ]
        self._lcd_mode_buttons = {}
        for label, mode_key in lcd_modes:
            btn = QPushButton(label)
            btn.setProperty("class", "scene-btn")
            btn.setProperty("active", "false")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _, m=mode_key: self._select_lcd_mode(m))
            mode_row.addWidget(btn)
            self._lcd_mode_buttons[mode_key] = btn
        c2_layout.addLayout(mode_row)

        layout.addWidget(card_lcd)

        # ---- 卡片 3: 定时提醒 (两行: 第一行循环番茄钟, 第二行久坐提醒) ----
        card_timer = CardContainer()
        c3_layout = QVBoxLayout(card_timer)
        c3_layout.setContentsMargins(10, 8, 10, 8)
        c3_layout.setSpacing(6)

        lbl_timer_title = QLabel("定时提醒")
        lbl_timer_title.setStyleSheet("font-size: 12px; font-weight: 600; color: #f8fafc;")
        c3_layout.addWidget(lbl_timer_title)

        # -- 第一行：循环番茄钟 (学习 <-> 休息) --
        pomo_top = QHBoxLayout()
        pomo_top.setSpacing(6)

        self.lbl_pomo_time = QLabel("30:00")
        self.lbl_pomo_time.setStyleSheet("font-size: 14px; font-family: Consolas, monospace; font-weight: 700; color: #f8fafc;")
        self.lbl_pomo_sub = QLabel("学习 · 待机")
        self.lbl_pomo_sub.setStyleSheet("font-size: 10px; color: #64748b;")

        self.btn_pomo = QPushButton("开始")
        self.btn_pomo.setFixedSize(38, 24)
        self.btn_pomo.setStyleSheet(
            "background: rgba(244, 63, 94, 0.18); border: 1px solid rgba(244, 63, 94, 0.3); "
            "border-radius: 6px; font-size: 11px; font-weight: 600; color: #fda4af;"
        )
        self.btn_pomo.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_pomo.clicked.connect(self.pomodoro_toggled.emit)

        self.btn_pomo_reset = QPushButton("重置")
        self.btn_pomo_reset.setProperty("class", "sub-btn")
        self.btn_pomo_reset.setFixedSize(38, 24)
        self.btn_pomo_reset.setStyleSheet("padding: 0; font-size: 11px;")
        self.btn_pomo_reset.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_pomo_reset.setToolTip("重置为本轮学习起点")
        self.btn_pomo_reset.clicked.connect(self.pomodoro_reset.emit)

        pomo_top.addWidget(self.lbl_pomo_time)
        pomo_top.addWidget(self.lbl_pomo_sub)
        pomo_top.addStretch()
        pomo_top.addWidget(self.btn_pomo)
        pomo_top.addWidget(self.btn_pomo_reset)
        c3_layout.addLayout(pomo_top)

        pomo_cfg_row = QHBoxLayout()
        pomo_cfg_row.setSpacing(4)

        lbl_f_tag = QLabel("学习")
        lbl_f_tag.setStyleSheet("font-size: 10px; color: #94a3b8;")
        self.btn_focus_minus = QPushButton("-")
        self.btn_focus_minus.setProperty("class", "sub-btn")
        self.btn_focus_minus.setFixedSize(18, 18)
        self.btn_focus_minus.setStyleSheet("padding: 0; font-size: 11px; font-weight: 600;")
        self.btn_focus_minus.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_focus_minus.setToolTip("学习时长 -5 分钟")
        self.btn_focus_minus.clicked.connect(lambda: self.pomodoro_focus_delta.emit(-5))

        self.lbl_focus_target = QLabel("30m")
        self.lbl_focus_target.setFixedWidth(28)
        self.lbl_focus_target.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_focus_target.setStyleSheet("font-size: 10px; font-family: Consolas, monospace; color: #cbd5e1;")

        self.btn_focus_plus = QPushButton("+")
        self.btn_focus_plus.setProperty("class", "sub-btn")
        self.btn_focus_plus.setFixedSize(18, 18)
        self.btn_focus_plus.setStyleSheet("padding: 0; font-size: 11px; font-weight: 600;")
        self.btn_focus_plus.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_focus_plus.setToolTip("学习时长 +5 分钟")
        self.btn_focus_plus.clicked.connect(lambda: self.pomodoro_focus_delta.emit(5))

        lbl_b_tag = QLabel("休息")
        lbl_b_tag.setStyleSheet("font-size: 10px; color: #94a3b8;")
        self.btn_break_minus = QPushButton("-")
        self.btn_break_minus.setProperty("class", "sub-btn")
        self.btn_break_minus.setFixedSize(18, 18)
        self.btn_break_minus.setStyleSheet("padding: 0; font-size: 11px; font-weight: 600;")
        self.btn_break_minus.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_break_minus.setToolTip("休息时长 -5 分钟")
        self.btn_break_minus.clicked.connect(lambda: self.pomodoro_break_delta.emit(-5))

        self.lbl_break_target = QLabel("10m")
        self.lbl_break_target.setFixedWidth(28)
        self.lbl_break_target.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_break_target.setStyleSheet("font-size: 10px; font-family: Consolas, monospace; color: #cbd5e1;")

        self.btn_break_plus = QPushButton("+")
        self.btn_break_plus.setProperty("class", "sub-btn")
        self.btn_break_plus.setFixedSize(18, 18)
        self.btn_break_plus.setStyleSheet("padding: 0; font-size: 11px; font-weight: 600;")
        self.btn_break_plus.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_break_plus.setToolTip("休息时长 +5 分钟")
        self.btn_break_plus.clicked.connect(lambda: self.pomodoro_break_delta.emit(5))

        pomo_cfg_row.addWidget(lbl_f_tag)
        pomo_cfg_row.addWidget(self.btn_focus_minus)
        pomo_cfg_row.addWidget(self.lbl_focus_target)
        pomo_cfg_row.addWidget(self.btn_focus_plus)
        pomo_cfg_row.addStretch()
        pomo_cfg_row.addWidget(lbl_b_tag)
        pomo_cfg_row.addWidget(self.btn_break_minus)
        pomo_cfg_row.addWidget(self.lbl_break_target)
        pomo_cfg_row.addWidget(self.btn_break_plus)
        c3_layout.addLayout(pomo_cfg_row)

        h_line = QFrame()
        h_line.setFrameShape(QFrame.Shape.HLine)
        h_line.setFixedHeight(1)
        h_line.setStyleSheet("background-color: rgba(255, 255, 255, 0.08); border: none;")
        c3_layout.addWidget(h_line)

        # -- 第二行：久坐提醒 --
        sed_row = QHBoxLayout()
        sed_row.setSpacing(5)

        self.lbl_sedentary_val = QLabel("0 / 50m")
        self.lbl_sedentary_val.setStyleSheet("font-size: 12px; font-family: Consolas, monospace; font-weight: 600; color: #cbd5e1;")
        self.lbl_sedentary_sub = QLabel("久坐")
        self.lbl_sedentary_sub.setStyleSheet("font-size: 10px; color: #64748b;")

        self.btn_sed_minus = QPushButton("-")
        self.btn_sed_minus.setProperty("class", "sub-btn")
        self.btn_sed_minus.setFixedSize(18, 18)
        self.btn_sed_minus.setStyleSheet("padding: 0; font-size: 11px; font-weight: 600;")
        self.btn_sed_minus.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_sed_minus.setToolTip("久坐阈值 -5 分钟")
        self.btn_sed_minus.clicked.connect(lambda: self.sedentary_delta.emit(-5))

        self.lbl_sed_target = QLabel("50m")
        self.lbl_sed_target.setFixedWidth(28)
        self.lbl_sed_target.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_sed_target.setStyleSheet("font-size: 10px; font-family: Consolas, monospace; color: #cbd5e1;")

        self.btn_sed_plus = QPushButton("+")
        self.btn_sed_plus.setProperty("class", "sub-btn")
        self.btn_sed_plus.setFixedSize(18, 18)
        self.btn_sed_plus.setStyleSheet("padding: 0; font-size: 11px; font-weight: 600;")
        self.btn_sed_plus.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_sed_plus.setToolTip("久坐阈值 +5 分钟")
        self.btn_sed_plus.clicked.connect(lambda: self.sedentary_delta.emit(5))

        self.btn_water = QPushButton("喝水")
        self.btn_water.setFixedSize(38, 24)
        self.btn_water.setStyleSheet(
            "background: rgba(59, 130, 246, 0.18); border: 1px solid rgba(59, 130, 246, 0.3); "
            "border-radius: 6px; font-size: 11px; font-weight: 600; color: #93c5fd;"
        )
        self.btn_water.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_water.setToolTip("记录喝水并重置久坐计时")
        self.btn_water.clicked.connect(self.water_drunk.emit)

        sed_row.addWidget(self.lbl_sedentary_val)
        sed_row.addWidget(self.lbl_sedentary_sub)
        sed_row.addStretch()
        sed_row.addWidget(self.btn_sed_minus)
        sed_row.addWidget(self.lbl_sed_target)
        sed_row.addWidget(self.btn_sed_plus)
        sed_row.addWidget(self.btn_water)
        c3_layout.addLayout(sed_row)

        layout.addWidget(card_timer)

        return view

    # ================= 极简设置视图 =================
    def _build_settings_view(self) -> QWidget:
        view = QWidget()
        layout = QVBoxLayout(view)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFixedHeight(290)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        scroll.setStyleSheet("""
            QScrollArea { border: none; background: transparent; }
            QWidget#scroll_content { background: transparent; }
        """)

        content = QWidget()
        content.setObjectName("scroll_content")
        c_layout = QVBoxLayout(content)
        c_layout.setContentsMargins(0, 0, 4, 0)
        c_layout.setSpacing(8)

        # 1. 挂灯自动化联动
        card_auto = CardContainer()
        ca_layout = QVBoxLayout(card_auto)
        ca_layout.setContentsMargins(10, 8, 10, 8)
        ca_layout.setSpacing(6)

        lbl_auto_title = QLabel("挂灯智能联动")
        lbl_auto_title.setStyleSheet("font-size: 11px; font-weight: 600; color: #38bdf8;")
        ca_layout.addWidget(lbl_auto_title)

        self.cb_screen_lock = QCheckBox("锁屏关灯 / 解锁恢复亮灯")
        self.cb_screen_lock.setToolTip("Win+L 锁屏或休眠时自动熄灭挂灯，解锁时恢复")
        ca_layout.addWidget(self.cb_screen_lock)

        row_fs = QHBoxLayout()
        row_fs.setSpacing(6)
        self.cb_fullscreen_game = QCheckBox("全屏沉浸自动压暗")
        self.cb_fullscreen_game.setToolTip("全屏游戏或视频观影时自动降光，退出时恢复")
        self.in_fullscreen_dim = QLineEdit()
        self.in_fullscreen_dim.setPlaceholderText("25")
        self.in_fullscreen_dim.setFixedWidth(36)
        self.in_fullscreen_dim.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lbl_fs_pct = QLabel("% 亮度")
        lbl_fs_pct.setStyleSheet("color: #94a3b8; font-size: 10px;")
        row_fs.addWidget(self.cb_fullscreen_game)
        row_fs.addStretch()
        row_fs.addWidget(self.in_fullscreen_dim)
        row_fs.addWidget(lbl_fs_pct)
        ca_layout.addLayout(row_fs)

        row_cam = QHBoxLayout()
        row_cam.setSpacing(6)
        self.cb_camera_fill = QCheckBox("摄像头会议自动补光")
        self.cb_camera_fill.setToolTip("微信/腾讯会议/飞书开启摄像头时调至高亮补光，结束恢复")
        self.in_camera_fill = QLineEdit()
        self.in_camera_fill.setPlaceholderText("100")
        self.in_camera_fill.setFixedWidth(36)
        self.in_camera_fill.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lbl_cam_pct = QLabel("% 亮度")
        lbl_cam_pct.setStyleSheet("color: #94a3b8; font-size: 10px;")
        row_cam.addWidget(self.cb_camera_fill)
        row_cam.addStretch()
        row_cam.addWidget(self.in_camera_fill)
        row_cam.addWidget(lbl_cam_pct)
        ca_layout.addLayout(row_cam)

        c_layout.addWidget(card_auto)

        # 2. 挂灯与点阵屏参数
        card_hw = CardContainer()
        chw_layout = QVBoxLayout(card_hw)
        chw_layout.setContentsMargins(10, 8, 10, 8)
        chw_layout.setSpacing(6)
        lbl_hw_title = QLabel("硬件连接配置")
        lbl_hw_title.setStyleSheet("font-size: 11px; font-weight: 600; color: #cbd5e1;")
        chw_layout.addWidget(lbl_hw_title)

        self.in_lamp_ip = QLineEdit()
        self.in_lamp_ip.setPlaceholderText("挂灯局域网 IP (如 192.168.1.237)")
        self.in_lamp_token = QLineEdit()
        self.in_lamp_token.setPlaceholderText("挂灯 32 位 Token")
        self.in_lcd_port = QLineEdit()
        self.in_lcd_port.setPlaceholderText("点阵屏串口 (默认 AUTO 自动识别)")

        chw_layout.addWidget(self.in_lamp_ip)
        chw_layout.addWidget(self.in_lamp_token)
        chw_layout.addWidget(self.in_lcd_port)
        c_layout.addWidget(card_hw)

        # 3. 定时提醒默认值
        card_t = CardContainer()
        ct_layout = QVBoxLayout(card_t)
        ct_layout.setContentsMargins(10, 8, 10, 8)
        ct_layout.setSpacing(6)
        lbl_t_title = QLabel("定时提醒默认时长")
        lbl_t_title.setStyleSheet("font-size: 11px; font-weight: 600; color: #cbd5e1;")
        ct_layout.addWidget(lbl_t_title)

        row_timer = QHBoxLayout()
        row_timer.setSpacing(6)
        self.in_pomo_focus_mins = QLineEdit()
        self.in_pomo_focus_mins.setPlaceholderText("学习 (分)")
        self.in_pomo_break_mins = QLineEdit()
        self.in_pomo_break_mins.setPlaceholderText("休息 (分)")
        self.in_sed_mins = QLineEdit()
        self.in_sed_mins.setPlaceholderText("久坐 (分)")
        row_timer.addWidget(self.in_pomo_focus_mins)
        row_timer.addWidget(self.in_pomo_break_mins)
        row_timer.addWidget(self.in_sed_mins)
        ct_layout.addLayout(row_timer)

        c_layout.addWidget(card_t)

        scroll.setWidget(content)
        layout.addWidget(scroll)

        btn_save = QPushButton("保存配置并返回")
        btn_save.setProperty("class", "primary-btn")
        btn_save.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_save.clicked.connect(self._save_and_return)
        layout.addWidget(btn_save)

        return view

    # ================= 动画平滑展示 / 隐藏 =================
    def smooth_show(self):
        self.adjustSize()
        screen = QApplication.primaryScreen().availableGeometry()
        margin = 12
        x = screen.right() - self.width() - margin
        y = screen.bottom() - self.height() - margin

        if y < screen.top() + margin:
            y = screen.top() + margin
        if x < screen.left() + margin:
            x = screen.left() + margin

        if not self._user_moved:
            self.move(x, y)

        self._anim.stop()
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(1.0)
        self.show()
        self._anim.start()
        self.activateWindow()

    def smooth_hide(self):
        self._anim.stop()
        self._anim.setStartValue(self.windowOpacity())
        self._anim.setEndValue(0.0)
        self._anim.finished.connect(self._do_hide)
        self._anim.start()

    def _do_hide(self):
        try:
            self._anim.finished.disconnect(self._do_hide)
        except Exception:
            pass
        self.hide()

    def _toggle_view(self):
        if self.stack.currentIndex() == 0:
            self._load_config_to_ui()
            self.stack.setCurrentIndex(1)
            self.btn_gear.setText("←")
            self.btn_gear.setToolTip("返回主控台")
        else:
            self.stack.setCurrentIndex(0)
            self.btn_gear.setText("⚙")
            self.btn_gear.setToolTip("设置")
        self.adjustSize()

    # ================= 滑块与操作交互 =================
    def _on_bri_slider(self, val: int):
        self.lbl_bri_val.setText(f"{val}%")
        self.light_brightness_changed.emit(val)

    def _on_temp_slider(self, val: int):
        val = round(val / 100) * 100
        self.lbl_temp_val.setText(f"{val}K")
        self.light_temp_changed.emit(val)

    def _apply_preset(self, bri: int, temp: int):
        self.slider_bri.setValue(bri)
        self.slider_temp.setValue(temp)
        self.lbl_bri_val.setText(f"{bri}%")
        self.lbl_temp_val.setText(f"{temp}K")
        self.light_scene_selected.emit(bri, temp)

    def _on_lcd_bri_slider(self, val: int):
        self.lbl_lcd_bri_val.setText(f"{val}%")
        self.lcd_brightness_changed.emit(val)

    def _select_lcd_mode(self, mode: str):
        self.update_lcd_mode(mode)
        self.lcd_mode_selected.emit(mode)

    def _load_config_to_ui(self):
        bri = self.cfg.get("lightbar", "current_brightness", 85)
        temp = self.cfg.get("lightbar", "current_temp", 5000)
        power = self.cfg.get("lightbar", "is_on", True)
        self.slider_bri.blockSignals(True)
        self.slider_temp.blockSignals(True)
        self.slider_bri.setValue(bri)
        self.slider_temp.setValue(temp)
        self.slider_bri.blockSignals(False)
        self.slider_temp.blockSignals(False)

        self.light_switch.blockSignals(True)
        self.light_switch.setChecked(power)
        self.light_switch.blockSignals(False)
        self.lbl_bri_val.setText(f"{bri}%")
        self.lbl_temp_val.setText(f"{temp}K")

        # 点阵屏配置
        lcd_auto = self.cfg.get("lcd", "auto_connect", True)
        lcd_bri = self.cfg.get("lcd", "brightness", 80)
        lcd_mode = self.cfg.get("lcd", "mode", "clock")
        self.lcd_switch.blockSignals(True)
        self.lcd_switch.setChecked(lcd_auto)
        self.lcd_switch.blockSignals(False)
        self.slider_lcd_bri.blockSignals(True)
        self.slider_lcd_bri.setValue(lcd_bri)
        self.slider_lcd_bri.blockSignals(False)
        self.lbl_lcd_bri_val.setText(f"{lcd_bri}%")
        self.update_lcd_mode(lcd_mode)

        # 智能联动配置
        self.cb_screen_lock.setChecked(self.cfg.get("automation", "screen_lock_sync", True))
        self.cb_fullscreen_game.setChecked(self.cfg.get("automation", "fullscreen_game_sync", True))
        self.in_fullscreen_dim.setText(str(self.cfg.get("automation", "fullscreen_dim_brightness", 25)))
        self.cb_camera_fill.setChecked(self.cfg.get("automation", "camera_sync", True))
        self.in_camera_fill.setText(str(self.cfg.get("automation", "camera_fill_brightness", 100)))

        # 硬件配置
        self.in_lamp_ip.setText(self.cfg.get("lightbar", "ip", "192.168.1.237"))
        self.in_lamp_token.setText(self.cfg.get("lightbar", "token", "09b3e686cec1bdb29dd6baa842ded2a0"))
        self.in_lcd_port.setText(self.cfg.get("lcd", "port", "AUTO"))

        # 定时配置
        focus_mins = self.cfg.get("timer", "pomodoro_focus_minutes", 30)
        break_mins = self.cfg.get("timer", "pomodoro_break_minutes", 10)
        sed_mins = self.cfg.get("timer", "sedentary_reminder_minutes", 50)
        self.in_pomo_focus_mins.setText(str(focus_mins))
        self.in_pomo_break_mins.setText(str(break_mins))
        self.in_sed_mins.setText(str(sed_mins))
        self.lbl_focus_target.setText(f"{focus_mins}m")
        self.lbl_break_target.setText(f"{break_mins}m")
        self.lbl_sed_target.setText(f"{sed_mins}m")

    def _save_and_return(self):
        data = {
            "automation": {
                "screen_lock_sync": self.cb_screen_lock.isChecked(),
                "fullscreen_game_sync": self.cb_fullscreen_game.isChecked(),
                "fullscreen_dim_brightness": int(self.in_fullscreen_dim.text().strip() or "25"),
                "camera_sync": self.cb_camera_fill.isChecked(),
                "camera_fill_brightness": int(self.in_camera_fill.text().strip() or "100"),
            },
            "lightbar": {
                "ip": self.in_lamp_ip.text().strip(),
                "token": self.in_lamp_token.text().strip(),
            },
            "lcd": {
                "port": self.in_lcd_port.text().strip() or "AUTO",
            },
            "timer": {
                "pomodoro_focus_minutes": int(self.in_pomo_focus_mins.text().strip() or "30"),
                "pomodoro_break_minutes": int(self.in_pomo_break_mins.text().strip() or "10"),
                "sedentary_reminder_minutes": int(self.in_sed_mins.text().strip() or "50"),
            },
        }
        self.settings_saved.emit(data)
        self._toggle_view()

    # ================= 状态刷新接口 =================
    def update_lcd_status(self, connected: bool, detail: str):
        if connected:
            self.lbl_lcd_status.setText(f"● {detail}")
            self.lbl_lcd_status.setStyleSheet("font-size: 10px; color: #10b981; font-weight: 600;")
        else:
            self.lbl_lcd_status.setText(detail or "未连接")
            self.lbl_lcd_status.setStyleSheet("font-size: 10px; color: #64748b;")

    def update_lcd_mode(self, mode: str):
        mode = (mode or "clock").lower()
        for key, btn in self._lcd_mode_buttons.items():
            is_active = key == mode
            btn.setProperty("active", "true" if is_active else "false")
            btn.style().unpolish(btn)
            btn.style().polish(btn)

    def update_timer_targets(self, focus_mins: int, break_mins: int, sed_mins: int):
        self.lbl_focus_target.setText(f"{focus_mins}m")
        self.lbl_break_target.setText(f"{break_mins}m")
        self.lbl_sed_target.setText(f"{sed_mins}m")

    def update_pomodoro(self, remaining_sec: int, time_str: str, state: str, phase: str = "focus", target_sec: int = 1800):
        self.lbl_pomo_time.setText(time_str)
        phase_cn = "休息" if phase == "break" else "学习"
        if state == "running":
            self.btn_pomo.setText("暂停")
            self.btn_pomo.setStyleSheet(
                "background: rgba(244, 63, 94, 0.35); border: 1px solid rgba(244, 63, 94, 0.6); "
                "border-radius: 6px; font-size: 11px; font-weight: 600; color: #ffffff;"
            )
            sub_color = "#10b981" if phase == "break" else "#f43f5e"
            self.lbl_pomo_sub.setText(f"{phase_cn} · 进行中")
            self.lbl_pomo_sub.setStyleSheet(f"font-size: 10px; color: {sub_color}; font-weight: 600;")
        elif state == "paused":
            self.btn_pomo.setText("继续")
            self.btn_pomo.setStyleSheet(
                "background: rgba(245, 158, 11, 0.25); border: 1px solid rgba(245, 158, 11, 0.5); "
                "border-radius: 6px; font-size: 11px; font-weight: 600; color: #fcd34d;"
            )
            self.lbl_pomo_sub.setText(f"{phase_cn} · 已暂停")
            self.lbl_pomo_sub.setStyleSheet("font-size: 10px; color: #f59e0b; font-weight: 600;")
        else:
            self.btn_pomo.setText("开始")
            self.btn_pomo.setStyleSheet(
                "background: rgba(244, 63, 94, 0.18); border: 1px solid rgba(244, 63, 94, 0.3); "
                "border-radius: 6px; font-size: 11px; font-weight: 600; color: #fda4af;"
            )
            self.lbl_pomo_sub.setText(f"{phase_cn} · 待机")
            self.lbl_pomo_sub.setStyleSheet("font-size: 10px; color: #64748b;")

    def update_health(self, active_mins: int, target_mins: int):
        self.lbl_sedentary_val.setText(f"{active_mins} / {target_mins}m")
        self.lbl_sed_target.setText(f"{target_mins}m")
        if active_mins >= target_mins:
            self.lbl_sedentary_sub.setText("该活动了!")
            self.lbl_sedentary_sub.setStyleSheet("font-size: 10px; color: #f59e0b; font-weight: 600;")
        else:
            self.lbl_sedentary_sub.setText("久坐")
            self.lbl_sedentary_sub.setStyleSheet("font-size: 10px; color: #64748b;")
