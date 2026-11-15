from PyQt6.QtCore import Qt, pyqtSignal, QPropertyAnimation, QEasingCurve
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QLineEdit, QStackedWidget, QFrame, QApplication, QCheckBox, QScrollArea
)

from ui_components import (
    DARK_STYLE, CardContainer, DurationChip, SwitchToggle, ModernSlider
)


class ConsoleFlyout(QWidget):
    """
    344px 极简工位中控台悬浮窗
    1. 屏幕挂灯：开关、亮度、色温与 4 组预设
    2. 点阵屏幕：开关即息屏、Auto 自动背光（跟随挂灯亮度）、显示模式切换，未连接全置灰禁用
    3. 定时提醒：两行清晰结构——循环番茄钟（学习/休息）+ 久坐提醒（点击/滚轮可调）
    """

    light_power_changed = pyqtSignal(bool)
    light_brightness_changed = pyqtSignal(int)
    light_temp_changed = pyqtSignal(int)
    light_scene_selected = pyqtSignal(int, int)

    lcd_power_changed = pyqtSignal(bool)
    lcd_auto_brightness_changed = pyqtSignal(bool)
    lcd_brightness_changed = pyqtSignal(int)
    lcd_mode_selected = pyqtSignal(str)

    pomodoro_toggled = pyqtSignal()
    pomodoro_reset = pyqtSignal()
    pomodoro_focus_changed = pyqtSignal(int)
    pomodoro_break_changed = pyqtSignal(int)
    sedentary_toggled = pyqtSignal()
    sedentary_reset = pyqtSignal()
    sedentary_changed = pyqtSignal(int)

    settings_saved = pyqtSignal(dict)

    def __init__(self, config_manager, parent=None):
        super().__init__(parent)
        self.cfg = config_manager
        self._drag_pos = None
        self._user_moved = False
        self._lcd_mode_buttons = {}
        self._lcd_auto_brightness = True
        self._lcd_connected = False

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.Tool |
            Qt.WindowType.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setFixedWidth(344)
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
        container_layout.setSpacing(10)

        # ================= 顶部 Header =================
        header_layout = QHBoxLayout()
        header_layout.setContentsMargins(2, 2, 2, 0)

        title_lbl = QLabel("工位中控台")
        title_lbl.setStyleSheet("color: #f8fafc; font-size: 13px; font-weight: 600; letter-spacing: 0.3px;")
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
        self.btn_close.setToolTip("关闭面板")
        self.btn_close.clicked.connect(self.smooth_hide)

        btn_box.addWidget(self.btn_gear)
        btn_box.addWidget(self.btn_close)
        header_layout.addLayout(btn_box)
        container_layout.addLayout(header_layout)

        # ================= 页面堆栈容器 =================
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
        layout.setSpacing(9)

        # ---- 卡片 1: 屏幕挂灯 ----
        card_light = CardContainer()
        c1_layout = QVBoxLayout(card_light)
        c1_layout.setContentsMargins(12, 10, 12, 10)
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

        preset_box = QHBoxLayout()
        preset_box.setSpacing(6)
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
        c2_layout.setContentsMargins(12, 10, 12, 10)
        c2_layout.setSpacing(7)

        c2_header = QHBoxLayout()
        self.lbl_lcd_title = QLabel("点阵屏幕")
        self.lbl_lcd_title.setStyleSheet("font-size: 12px; font-weight: 600; color: #f8fafc;")

        self.lcd_switch = SwitchToggle(checked=True)
        self.lcd_switch.setToolTip("点阵屏开关（关闭即息屏）")
        self.lcd_switch.toggled.connect(self.lcd_power_changed.emit)

        c2_header.addWidget(self.lbl_lcd_title)
        c2_header.addStretch()
        c2_header.addWidget(self.lcd_switch)
        c2_layout.addLayout(c2_header)

        # 背光调节行 + Auto 开关
        lcd_bri_box = QVBoxLayout()
        lcd_bri_box.setSpacing(2)
        lcd_bri_title = QHBoxLayout()
        lcd_bri_title.setSpacing(6)
        lbl_lcd_bri = QLabel("背光")
        lbl_lcd_bri.setStyleSheet("font-size: 11px; color: #94a3b8;")

        self.btn_lcd_auto = QPushButton("Auto")
        self.btn_lcd_auto.setProperty("class", "pill-toggle")
        self.btn_lcd_auto.setProperty("active", "true")
        self.btn_lcd_auto.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_lcd_auto.setToolTip("开启后点阵屏背光自动跟随屏幕挂灯亮度")
        self.btn_lcd_auto.clicked.connect(self._toggle_lcd_auto)

        self.lbl_lcd_bri_val = QLabel("85%")
        self.lbl_lcd_bri_val.setStyleSheet("font-size: 11px; font-family: Consolas, monospace; color: #cbd5e1;")

        lcd_bri_title.addWidget(lbl_lcd_bri)
        lcd_bri_title.addStretch()
        lcd_bri_title.addWidget(self.btn_lcd_auto)
        lcd_bri_title.addWidget(self.lbl_lcd_bri_val)

        self.slider_lcd_bri = ModernSlider(0, 100, step=1, is_temp=False)
        self.slider_lcd_bri.setValue(85)
        self.slider_lcd_bri.valueChanged.connect(self._on_lcd_bri_slider)

        lcd_bri_box.addLayout(lcd_bri_title)
        lcd_bri_box.addWidget(self.slider_lcd_bri)
        c2_layout.addLayout(lcd_bri_box)

        # 显示内容切换按钮 (无息屏按钮)
        mode_row = QHBoxLayout()
        mode_row.setSpacing(6)
        lcd_modes = [
            ("时钟", "clock"),
            ("状态", "stats"),
            ("番茄", "pomo"),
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

        # ---- 卡片 3: 定时提醒 (干净清晰的两行结构) ----
        card_timer = CardContainer()
        c3_layout = QVBoxLayout(card_timer)
        c3_layout.setContentsMargins(12, 10, 12, 10)
        c3_layout.setSpacing(8)

        lbl_timer_title = QLabel("定时提醒")
        lbl_timer_title.setStyleSheet("font-size: 12px; font-weight: 600; color: #f8fafc;")
        c3_layout.addWidget(lbl_timer_title)

        # 第一行：循环番茄钟
        pomo_block = QVBoxLayout()
        pomo_block.setSpacing(6)

        pomo_main_row = QHBoxLayout()
        pomo_main_row.setSpacing(8)

        self.lbl_pomo_time = QLabel("30:00")
        self.lbl_pomo_time.setStyleSheet(
            "font-size: 18px; font-family: Consolas, monospace; font-weight: 700; color: #f8fafc;"
        )

        self.lbl_pomo_sub = QLabel("学习 · 待机")
        self.lbl_pomo_sub.setStyleSheet("font-size: 11px; color: #64748b; font-weight: 500;")

        self.btn_pomo = QPushButton("开始")
        self.btn_pomo.setFixedSize(44, 25)
        self.btn_pomo.setStyleSheet(
            "background: rgba(244, 63, 94, 0.18); border: 1px solid rgba(244, 63, 94, 0.35); "
            "border-radius: 7px; font-size: 11px; font-weight: 600; color: #fda4af;"
        )
        self.btn_pomo.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_pomo.clicked.connect(self.pomodoro_toggled.emit)

        self.btn_pomo_reset = QPushButton("重置")
        self.btn_pomo_reset.setProperty("class", "sub-btn")
        self.btn_pomo_reset.setFixedSize(44, 25)
        self.btn_pomo_reset.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_pomo_reset.setToolTip("重置当前循环番茄钟")
        self.btn_pomo_reset.clicked.connect(self.pomodoro_reset.emit)

        pomo_main_row.addWidget(self.lbl_pomo_time)
        pomo_main_row.addWidget(self.lbl_pomo_sub)
        pomo_main_row.addStretch()
        pomo_main_row.addWidget(self.btn_pomo)
        pomo_main_row.addWidget(self.btn_pomo_reset)
        pomo_block.addLayout(pomo_main_row)

        pomo_chip_row = QHBoxLayout()
        pomo_chip_row.setSpacing(6)

        self.chip_focus = DurationChip("学习", 30, 1, 180, [15, 25, 30, 45, 60], step=5)
        self.chip_focus.value_changed.connect(self.pomodoro_focus_changed.emit)

        self.chip_break = DurationChip("休息", 10, 1, 60, [5, 10, 15, 20], step=5)
        self.chip_break.value_changed.connect(self.pomodoro_break_changed.emit)

        lbl_cycle_hint = QLabel("循环切换")
        lbl_cycle_hint.setStyleSheet("font-size: 10px; color: #475569;")

        pomo_chip_row.addWidget(self.chip_focus)
        pomo_chip_row.addWidget(self.chip_break)
        pomo_chip_row.addStretch()
        pomo_chip_row.addWidget(lbl_cycle_hint)
        pomo_block.addLayout(pomo_chip_row)

        c3_layout.addLayout(pomo_block)

        h_line = QFrame()
        h_line.setFrameShape(QFrame.Shape.HLine)
        h_line.setFixedHeight(1)
        h_line.setStyleSheet("background-color: rgba(255, 255, 255, 0.08); border: none;")
        c3_layout.addWidget(h_line)

        # 第二行：久坐提醒（与番茄钟同级、同构对称设计）
        sed_block = QVBoxLayout()
        sed_block.setSpacing(6)

        sed_main_row = QHBoxLayout()
        sed_main_row.setSpacing(8)

        self.lbl_sed_time = QLabel("50:00")
        self.lbl_sed_time.setStyleSheet(
            "font-size: 18px; font-family: Consolas, monospace; font-weight: 700; color: #f8fafc;"
        )

        self.lbl_sedentary_sub = QLabel("久坐 · 监测中")
        self.lbl_sedentary_sub.setStyleSheet("font-size: 11px; color: #38bdf8; font-weight: 600;")

        self.btn_sed_toggle = QPushButton("暂停")
        self.btn_sed_toggle.setFixedSize(44, 25)
        self.btn_sed_toggle.setStyleSheet(
            "background: rgba(59, 130, 246, 0.30); border: 1px solid rgba(59, 130, 246, 0.55); "
            "border-radius: 7px; font-size: 11px; font-weight: 600; color: #ffffff;"
        )
        self.btn_sed_toggle.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_sed_toggle.clicked.connect(self.sedentary_toggled.emit)

        self.btn_sed_reset = QPushButton("重置")
        self.btn_sed_reset.setProperty("class", "sub-btn")
        self.btn_sed_reset.setFixedSize(44, 25)
        self.btn_sed_reset.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_sed_reset.setToolTip("喝水/活动后重置久坐计时")
        self.btn_sed_reset.clicked.connect(self.sedentary_reset.emit)

        sed_main_row.addWidget(self.lbl_sed_time)
        sed_main_row.addWidget(self.lbl_sedentary_sub)
        sed_main_row.addStretch()
        sed_main_row.addWidget(self.btn_sed_toggle)
        sed_main_row.addWidget(self.btn_sed_reset)
        sed_block.addLayout(sed_main_row)

        sed_chip_row = QHBoxLayout()
        sed_chip_row.setSpacing(6)

        self.chip_sedentary = DurationChip("间隔", 50, 10, 240, [30, 45, 50, 60, 90], step=5)
        self.chip_sedentary.value_changed.connect(self.sedentary_changed.emit)

        lbl_sed_hint = QLabel("活跃倒计时")
        lbl_sed_hint.setStyleSheet("font-size: 10px; color: #475569;")

        sed_chip_row.addWidget(self.chip_sedentary)
        sed_chip_row.addStretch()
        sed_chip_row.addWidget(lbl_sed_hint)
        sed_block.addLayout(sed_chip_row)

        c3_layout.addLayout(sed_block)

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
        scroll.setFixedHeight(310)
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

        # 2. 硬件连接配置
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

        # 3. 定时提醒默认时长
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

    def _toggle_lcd_auto(self):
        self.set_lcd_auto_brightness(not self._lcd_auto_brightness)
        self.lcd_auto_brightness_changed.emit(self._lcd_auto_brightness)

    def _on_lcd_bri_slider(self, val: int):
        self.lbl_lcd_bri_val.setText(f"{val}%")
        if self._lcd_auto_brightness:
            self.set_lcd_auto_brightness(False)
            self.lcd_auto_brightness_changed.emit(False)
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
        lcd_power = self.cfg.get("lcd", "power", True)
        lcd_auto_bri = self.cfg.get("lcd", "auto_brightness", True)
        lcd_bri = bri if lcd_auto_bri else self.cfg.get("lcd", "brightness", 80)
        lcd_mode = self.cfg.get("lcd", "mode", "clock")
        self.lcd_switch.blockSignals(True)
        self.lcd_switch.setChecked(lcd_power)
        self.lcd_switch.blockSignals(False)
        self.set_lcd_auto_brightness(lcd_auto_bri)
        self.sync_lcd_brightness_display(lcd_bri)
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
        self.update_timer_targets(focus_mins, break_mins, sed_mins)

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
    def update_lcd_status(self, connected: bool, detail: str = ""):
        self._lcd_connected = bool(connected)
        self.lcd_switch.setEnabled(connected)
        self.btn_lcd_auto.setEnabled(connected)
        self.slider_lcd_bri.setEnabled(connected)
        for btn in self._lcd_mode_buttons.values():
            btn.setEnabled(connected)
        self.lbl_lcd_title.setStyleSheet(
            "font-size: 12px; font-weight: 600; color: #f8fafc;"
            if connected else
            "font-size: 12px; font-weight: 600; color: #64748b;"
        )

    def set_lcd_auto_brightness(self, enabled: bool):
        self._lcd_auto_brightness = bool(enabled)
        self.btn_lcd_auto.setProperty("active", "true" if self._lcd_auto_brightness else "false")
        self.btn_lcd_auto.style().unpolish(self.btn_lcd_auto)
        self.btn_lcd_auto.style().polish(self.btn_lcd_auto)

    def sync_lcd_brightness_display(self, val: int):
        val = max(0, min(100, int(val)))
        self.slider_lcd_bri.blockSignals(True)
        self.slider_lcd_bri.setValue(val)
        self.slider_lcd_bri.blockSignals(False)
        self.lbl_lcd_bri_val.setText(f"{val}%")

    def update_lcd_mode(self, mode: str):
        mode = (mode or "clock").lower()
        if mode not in self._lcd_mode_buttons:
            mode = "clock"
        for key, btn in self._lcd_mode_buttons.items():
            is_active = key == mode
            btn.setProperty("active", "true" if is_active else "false")
            btn.style().unpolish(btn)
            btn.style().polish(btn)

    def update_timer_targets(self, focus_mins: int, break_mins: int, sed_mins: int):
        self.chip_focus.set_value(focus_mins)
        self.chip_break.set_value(break_mins)
        self.chip_sedentary.set_value(sed_mins)

    def update_pomodoro(self, remaining_sec: int, time_str: str, state: str, phase: str = "focus", target_sec: int = 1800):
        self.lbl_pomo_time.setText(time_str)
        phase_cn = "休息" if phase == "break" else "学习"
        if state == "running":
            self.btn_pomo.setText("暂停")
            self.btn_pomo.setStyleSheet(
                "background: rgba(244, 63, 94, 0.35); border: 1px solid rgba(244, 63, 94, 0.6); "
                "border-radius: 7px; font-size: 11px; font-weight: 600; color: #ffffff;"
            )
            sub_color = "#10b981" if phase == "break" else "#f43f5e"
            self.lbl_pomo_sub.setText(f"{phase_cn} · 进行中")
            self.lbl_pomo_sub.setStyleSheet(f"font-size: 11px; color: {sub_color}; font-weight: 600;")
        elif state == "paused":
            self.btn_pomo.setText("继续")
            self.btn_pomo.setStyleSheet(
                "background: rgba(245, 158, 11, 0.25); border: 1px solid rgba(245, 158, 11, 0.5); "
                "border-radius: 7px; font-size: 11px; font-weight: 600; color: #fcd34d;"
            )
            self.lbl_pomo_sub.setText(f"{phase_cn} · 已暂停")
            self.lbl_pomo_sub.setStyleSheet("font-size: 11px; color: #f59e0b; font-weight: 600;")
        else:
            self.btn_pomo.setText("开始")
            self.btn_pomo.setStyleSheet(
                "background: rgba(244, 63, 94, 0.18); border: 1px solid rgba(244, 63, 94, 0.35); "
                "border-radius: 7px; font-size: 11px; font-weight: 600; color: #fda4af;"
            )
            self.lbl_pomo_sub.setText(f"{phase_cn} · 待机")
            self.lbl_pomo_sub.setStyleSheet("font-size: 11px; color: #64748b; font-weight: 500;")

    def update_health(self, remaining_sec: int, time_str: str, status: str, target_mins: int):
        self.lbl_sed_time.setText(time_str)
        self.chip_sedentary.set_value(target_mins)
        if status == "paused":
            self.btn_sed_toggle.setText("继续")
            self.btn_sed_toggle.setStyleSheet(
                "background: rgba(245, 158, 11, 0.25); border: 1px solid rgba(245, 158, 11, 0.5); "
                "border-radius: 7px; font-size: 11px; font-weight: 600; color: #fcd34d;"
            )
            self.lbl_sedentary_sub.setText("久坐 · 已暂停")
            self.lbl_sedentary_sub.setStyleSheet("font-size: 11px; color: #f59e0b; font-weight: 600;")
        elif status == "alert":
            self.btn_sed_toggle.setText("暂停")
            self.btn_sed_toggle.setStyleSheet(
                "background: rgba(245, 158, 11, 0.32); border: 1px solid rgba(245, 158, 11, 0.6); "
                "border-radius: 7px; font-size: 11px; font-weight: 600; color: #ffffff;"
            )
            self.lbl_sedentary_sub.setText("久坐 · 该活动了")
            self.lbl_sedentary_sub.setStyleSheet("font-size: 11px; color: #f59e0b; font-weight: 600;")
        elif status == "away":
            self.btn_sed_toggle.setText("暂停")
            self.btn_sed_toggle.setStyleSheet(
                "background: rgba(59, 130, 246, 0.18); border: 1px solid rgba(59, 130, 246, 0.35); "
                "border-radius: 7px; font-size: 11px; font-weight: 600; color: #93c5fd;"
            )
            self.lbl_sedentary_sub.setText("久坐 · 暂离暂停")
            self.lbl_sedentary_sub.setStyleSheet("font-size: 11px; color: #64748b; font-weight: 500;")
        else:
            self.btn_sed_toggle.setText("暂停")
            self.btn_sed_toggle.setStyleSheet(
                "background: rgba(59, 130, 246, 0.30); border: 1px solid rgba(59, 130, 246, 0.55); "
                "border-radius: 7px; font-size: 11px; font-weight: 600; color: #ffffff;"
            )
            self.lbl_sedentary_sub.setText("久坐 · 监测中")
            self.lbl_sedentary_sub.setStyleSheet("font-size: 11px; color: #38bdf8; font-weight: 600;")
