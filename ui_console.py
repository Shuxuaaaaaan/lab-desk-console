from PyQt6.QtCore import Qt, pyqtSignal, QPoint, QPropertyAnimation, QEasingCurve
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QLineEdit, QStackedWidget, QFrame, QApplication, QCheckBox, QScrollArea
)
from PyQt6.QtGui import QColor

from ui_components import (
    DARK_STYLE, CardContainer, DevicePill, SwitchToggle, ModernSlider
)


class ConsoleFlyout(QWidget):
    """
    320px 极简工位中控台悬浮窗
    - 支持按住窗口任意空白区域或顶栏自由拖拽移动
    - 移除了冗余的服务器监控，精简高度，杜绝底栏被屏幕遮挡
    - 丝滑平滑淡入/淡出动画 (QPropertyAnimation)
    - 独立关闭按钮 (✕) 与齿轮设置切换
    - 纯文字外设电量胶囊 (键盘 / 鼠标 / 耳机)
    """

    light_power_changed = pyqtSignal(bool)
    light_brightness_changed = pyqtSignal(int)
    light_temp_changed = pyqtSignal(int)
    light_scene_selected = pyqtSignal(int, int)

    pomodoro_toggled = pyqtSignal()
    water_drunk = pyqtSignal()
    settings_saved = pyqtSignal(dict)

    def __init__(self, config_manager, parent=None):
        super().__init__(parent)
        self.cfg = config_manager
        self._drag_pos = None
        
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.Tool |
            Qt.WindowType.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setFixedWidth(320)
        self.setStyleSheet(DARK_STYLE)

        # 淡入淡出动画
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
            self.move(event.globalPosition().toPoint() - self._drag_pos)
            event.accept()

    def mouseReleaseEvent(self, event):
        self._drag_pos = None
        event.accept()

    def _init_ui(self):
        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(6, 6, 6, 6)

        # 外层深色主卡片容器 (#101216)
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

        # 左侧手机在场指示
        presence_box = QHBoxLayout()
        presence_box.setSpacing(8)
        self.status_dot = QLabel("●")
        self.status_dot.setStyleSheet("color: #10b981; font-size: 13px;")
        self.status_text = QLabel("工位在线")
        self.status_text.setStyleSheet("color: #e2e8f0; font-size: 12px; font-weight: 600;")
        presence_box.addWidget(self.status_dot)
        presence_box.addWidget(self.status_text)
        header_layout.addLayout(presence_box)

        header_layout.addStretch()

        # 右侧操作按钮组：设置 ⚙ 与 关闭 ✕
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

    # ================= 主控制面板 (去除了服务器监控) =================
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

        # 顶栏：标题 + 开关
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

        # ---- 卡片 2: 外设电量 (纯文字单项胶囊) ----
        card_bt = CardContainer()
        c2_layout = QVBoxLayout(card_bt)
        c2_layout.setContentsMargins(10, 8, 10, 8)
        c2_layout.setSpacing(6)

        lbl_bt_title = QLabel("外设电量")
        lbl_bt_title.setStyleSheet("font-size: 12px; font-weight: 600; color: #f8fafc;")
        c2_layout.addWidget(lbl_bt_title)

        bt_grid = QHBoxLayout()
        bt_grid.setSpacing(5)
        self.pill_kb = DevicePill("键盘")
        self.pill_mouse = DevicePill("鼠标")
        self.pill_headset = DevicePill("耳机")

        # 默认缓存初始化展示，避免启动瞬间闪烁“未连接”
        self.pill_kb.set_status(battery=95, connected=True)
        self.pill_mouse.set_status(battery=90, connected=True)
        self.pill_headset.set_status(battery=None, connected=False)

        bt_grid.addWidget(self.pill_kb)
        bt_grid.addWidget(self.pill_mouse)
        bt_grid.addWidget(self.pill_headset)
        c2_layout.addLayout(bt_grid)

        layout.addWidget(card_bt)

        # ---- 卡片 3: 定时提醒 (番茄钟 & 久坐喝水) ----
        card_timer = CardContainer()
        c3_layout = QVBoxLayout(card_timer)
        c3_layout.setContentsMargins(10, 8, 10, 8)
        c3_layout.setSpacing(6)

        lbl_timer_title = QLabel("定时提醒")
        lbl_timer_title.setStyleSheet("font-size: 12px; font-weight: 600; color: #f8fafc;")
        c3_layout.addWidget(lbl_timer_title)

        timer_row = QHBoxLayout()
        timer_row.setContentsMargins(0, 0, 0, 0)

        # 番茄钟部分
        pomo_box = QHBoxLayout()
        pomo_box.setSpacing(6)
        self.btn_pomo = QPushButton("开始")
        self.btn_pomo.setFixedSize(38, 26)
        self.btn_pomo.setStyleSheet("background: rgba(244, 63, 94, 0.18); border: 1px solid rgba(244, 63, 94, 0.3); border-radius: 6px; font-size: 11px; font-weight: 600; color: #fda4af;")
        self.btn_pomo.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_pomo.clicked.connect(self.pomodoro_toggled.emit)

        pomo_text_box = QVBoxLayout()
        pomo_text_box.setSpacing(0)
        self.lbl_pomo_time = QLabel("25:00")
        self.lbl_pomo_time.setStyleSheet("font-size: 12px; font-family: Consolas, monospace; font-weight: 600; color: #f8fafc;")
        self.lbl_pomo_sub = QLabel("番茄专注")
        self.lbl_pomo_sub.setStyleSheet("font-size: 10px; color: #64748b;")
        pomo_text_box.addWidget(self.lbl_pomo_time)
        pomo_text_box.addWidget(self.lbl_pomo_sub)

        pomo_box.addWidget(self.btn_pomo)
        pomo_box.addLayout(pomo_text_box)
        timer_row.addLayout(pomo_box)

        timer_row.addStretch()

        # 分割竖线
        v_line = QFrame()
        v_line.setFrameShape(QFrame.Shape.VLine)
        v_line.setStyleSheet("color: rgba(255, 255, 255, 0.1);")
        timer_row.addWidget(v_line)

        timer_row.addStretch()

        # 久坐关怀
        health_box = QHBoxLayout()
        health_box.setSpacing(6)
        health_text_box = QVBoxLayout()
        health_text_box.setSpacing(0)
        self.lbl_sedentary_val = QLabel("0 / 50m")
        self.lbl_sedentary_val.setStyleSheet("font-size: 12px; font-family: Consolas, monospace; color: #cbd5e1;")
        self.lbl_sedentary_sub = QLabel("久坐提醒")
        self.lbl_sedentary_sub.setStyleSheet("font-size: 10px; color: #64748b;")
        health_text_box.addWidget(self.lbl_sedentary_val)
        health_text_box.addWidget(self.lbl_sedentary_sub)

        self.btn_water = QPushButton("喝水")
        self.btn_water.setFixedSize(38, 26)
        self.btn_water.setStyleSheet("background: rgba(59, 130, 246, 0.18); border: 1px solid rgba(59, 130, 246, 0.3); border-radius: 6px; font-size: 11px; font-weight: 600; color: #93c5fd;")
        self.btn_water.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_water.setToolTip("记录喝水并重置久坐计时")
        self.btn_water.clicked.connect(self.water_drunk.emit)

        health_box.addLayout(health_text_box)
        health_box.addWidget(self.btn_water)
        timer_row.addLayout(health_box)

        c3_layout.addLayout(timer_row)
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
        scroll.setFixedHeight(300)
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

        # 1. 自动化与智能联动
        card_auto = CardContainer()
        ca_layout = QVBoxLayout(card_auto)
        ca_layout.setContentsMargins(10, 8, 10, 8)
        ca_layout.setSpacing(6)

        lbl_auto_title = QLabel("智能联动与自动化")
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

        self.cb_presence_light = QCheckBox("离座感应熄灯 / 回座亮灯")
        self.cb_presence_light.setToolTip("手机离座判定超时后自动灭灯，回归时自动点亮")
        ca_layout.addWidget(self.cb_presence_light)

        c_layout.addWidget(card_auto)

        # 2. 挂灯硬件与提醒偏好
        card_l = CardContainer()
        cl_layout = QVBoxLayout(card_l)
        cl_layout.setContentsMargins(10, 8, 10, 8)
        cl_layout.setSpacing(6)
        lbl_l_title = QLabel("挂灯与提醒偏好")
        lbl_l_title.setStyleSheet("font-size: 11px; font-weight: 600; color: #cbd5e1;")
        cl_layout.addWidget(lbl_l_title)

        self.in_lamp_ip = QLineEdit()
        self.in_lamp_ip.setPlaceholderText("挂灯局域网 IP (如 192.168.1.237)")
        self.in_lamp_token = QLineEdit()
        self.in_lamp_token.setPlaceholderText("挂灯 32 位 Token")

        row_timer = QHBoxLayout()
        row_timer.setSpacing(6)
        self.in_pomo_mins = QLineEdit()
        self.in_pomo_mins.setPlaceholderText("番茄 (分)")
        self.in_sed_mins = QLineEdit()
        self.in_sed_mins.setPlaceholderText("久坐 (分)")
        row_timer.addWidget(self.in_pomo_mins)
        row_timer.addWidget(self.in_sed_mins)

        cl_layout.addWidget(self.in_lamp_ip)
        cl_layout.addWidget(self.in_lamp_token)
        cl_layout.addLayout(row_timer)
        c_layout.addWidget(card_l)

        # 3. 手机在座近场判定
        card_p = CardContainer()
        cp_layout = QVBoxLayout(card_p)
        cp_layout.setContentsMargins(10, 8, 10, 8)
        cp_layout.setSpacing(6)
        lbl_p_title = QLabel("手机在场判定")
        lbl_p_title.setStyleSheet("font-size: 11px; font-weight: 600; color: #cbd5e1;")
        cp_layout.addWidget(lbl_p_title)

        self.in_phone_ip = QLineEdit()
        self.in_phone_ip.setPlaceholderText("手机局域网 IP")
        self.in_phone_bt = QLineEdit()
        self.in_phone_bt.setPlaceholderText("手机蓝牙名称")
        self.in_away_timeout = QLineEdit()
        self.in_away_timeout.setPlaceholderText("离座超时 (秒, 默认 180)")
        cp_layout.addWidget(self.in_phone_ip)
        cp_layout.addWidget(self.in_phone_bt)
        cp_layout.addWidget(self.in_away_timeout)

        row_cd = QHBoxLayout()
        row_cd.setSpacing(6)
        self.in_countdown_sec = QLineEdit()
        self.in_countdown_sec.setPlaceholderText("倒计时 (秒, 默认 30)")
        self.in_snooze_min = QLineEdit()
        self.in_snooze_min.setPlaceholderText("确认延后 (分, 默认 30)")
        row_cd.addWidget(self.in_countdown_sec)
        row_cd.addWidget(self.in_snooze_min)
        cp_layout.addLayout(row_cd)

        self.cb_auto_lock = QCheckBox("超时未确认自动「锁屏并关灯」")
        self.cb_auto_lock.setToolTip("离网倒计时结束未点击「我在工位」时，自动锁定 Windows 并关灯")
        cp_layout.addWidget(self.cb_auto_lock)

        c_layout.addWidget(card_p)

        scroll.setWidget(content)
        layout.addWidget(scroll)

        # 保存并返回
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
        
        # 边界保护，确保绝不超出屏幕可见范围
        if y < screen.top() + margin:
            y = screen.top() + margin
        if x < screen.left() + margin:
            x = screen.left() + margin

        # 只有在初次打开或未被手动拖拽移动到其他位置时才吸附到右下角
        if not hasattr(self, "_user_moved") or not self._user_moved:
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

    def _load_config_to_ui(self):
        bri = self.cfg.get("lightbar", "current_brightness", 85)
        temp = self.cfg.get("lightbar", "current_temp", 5000)
        power = self.cfg.get("lightbar", "is_on", True)
        self.slider_bri.setValue(bri)
        self.slider_temp.setValue(temp)
        self.light_switch.setChecked(power)
        self.lbl_bri_val.setText(f"{bri}%")
        self.lbl_temp_val.setText(f"{temp}K")

        # 智能联动配置
        self.cb_screen_lock.setChecked(self.cfg.get("automation", "screen_lock_sync", True))
        self.cb_fullscreen_game.setChecked(self.cfg.get("automation", "fullscreen_game_sync", True))
        self.in_fullscreen_dim.setText(str(self.cfg.get("automation", "fullscreen_dim_brightness", 25)))
        self.cb_camera_fill.setChecked(self.cfg.get("automation", "camera_sync", True))
        self.in_camera_fill.setText(str(self.cfg.get("automation", "camera_fill_brightness", 100)))
        self.cb_presence_light.setChecked(self.cfg.get("automation", "presence_auto_light", True))

        self.in_phone_ip.setText(self.cfg.get("presence", "phone_ip", "192.168.31.50"))
        self.in_phone_bt.setText(self.cfg.get("presence", "phone_bt_name", "iPhone"))
        self.in_away_timeout.setText(str(self.cfg.get("presence", "away_timeout_seconds", 180)))
        self.in_countdown_sec.setText(str(self.cfg.get("presence", "countdown_seconds", 30)))
        self.in_snooze_min.setText(str(self.cfg.get("presence", "snooze_duration_minutes", 30)))
        self.cb_auto_lock.setChecked(self.cfg.get("presence", "auto_lock_and_turn_off", True))

        self.in_lamp_ip.setText(self.cfg.get("lightbar", "ip", "192.168.1.237"))
        self.in_lamp_token.setText(self.cfg.get("lightbar", "token", "09b3e686cec1bdb29dd6baa842ded2a0"))
        self.in_pomo_mins.setText(str(self.cfg.get("timer", "pomodoro_minutes", 25)))
        self.in_sed_mins.setText(str(self.cfg.get("timer", "sedentary_reminder_minutes", 50)))

    def _save_and_return(self):
        data = {
            "automation": {
                "screen_lock_sync": self.cb_screen_lock.isChecked(),
                "fullscreen_game_sync": self.cb_fullscreen_game.isChecked(),
                "fullscreen_dim_brightness": int(self.in_fullscreen_dim.text().strip() or "25"),
                "camera_sync": self.cb_camera_fill.isChecked(),
                "camera_fill_brightness": int(self.in_camera_fill.text().strip() or "100"),
                "presence_auto_light": self.cb_presence_light.isChecked()
            },
            "presence": {
                "phone_ip": self.in_phone_ip.text().strip(),
                "phone_bt_name": self.in_phone_bt.text().strip(),
                "away_timeout_seconds": int(self.in_away_timeout.text().strip() or "180"),
                "countdown_seconds": int(self.in_countdown_sec.text().strip() or "30"),
                "snooze_duration_minutes": int(self.in_snooze_min.text().strip() or "30"),
                "auto_lock_and_turn_off": self.cb_auto_lock.isChecked(),
                "auto_turn_off_light": self.cb_presence_light.isChecked()
            },
            "lightbar": {
                "ip": self.in_lamp_ip.text().strip(),
                "token": self.in_lamp_token.text().strip()
            },
            "timer": {
                "pomodoro_minutes": int(self.in_pomo_mins.text().strip() or "25"),
                "sedentary_reminder_minutes": int(self.in_sed_mins.text().strip() or "50")
            }
        }
        self.settings_saved.emit(data)
        self._toggle_view()

    # ================= 状态刷新接口 =================
    def update_presence(self, is_present: bool):
        if is_present:
            self.status_dot.setText("●")
            self.status_dot.setStyleSheet("color: #10b981; font-size: 13px;")
            self.status_text.setText("工位在线")
        else:
            self.status_dot.setText("●")
            self.status_dot.setStyleSheet("color: #64748b; font-size: 13px;")
            self.status_text.setText("已离座")

    def update_bluetooth_dict(self, devs: dict):
        kb_bat = devs.get("keyboard")
        mouse_bat = devs.get("mouse")
        headset_bat = devs.get("headset")

        self.pill_kb.set_status(battery=kb_bat, connected=(kb_bat is not None))
        self.pill_mouse.set_status(battery=mouse_bat, connected=(mouse_bat is not None))
        self.pill_headset.set_status(battery=headset_bat, connected=(headset_bat is not None))

    def update_pomodoro(self, remaining_sec: int, time_str: str, running: bool):
        self.lbl_pomo_time.setText(time_str)
        if running:
            self.btn_pomo.setText("暂停")
            self.btn_pomo.setStyleSheet("background: rgba(244, 63, 94, 0.35); border: 1px solid rgba(244, 63, 94, 0.6); border-radius: 6px; font-size: 11px; font-weight: 600; color: #ffffff;")
            self.lbl_pomo_sub.setText("专注中...")
            self.lbl_pomo_sub.setStyleSheet("font-size: 10px; color: #f43f5e; font-weight: 600;")
        else:
            self.btn_pomo.setText("开始")
            self.btn_pomo.setStyleSheet("background: rgba(244, 63, 94, 0.18); border: 1px solid rgba(244, 63, 94, 0.3); border-radius: 6px; font-size: 11px; font-weight: 600; color: #fda4af;")
            self.lbl_pomo_sub.setText("番茄专注")
            self.lbl_pomo_sub.setStyleSheet("font-size: 10px; color: #64748b;")

    def update_health(self, active_mins: int, target_mins: int):
        self.lbl_sedentary_val.setText(f"{active_mins} / {target_mins}m")
        if active_mins >= target_mins:
            self.lbl_sedentary_sub.setText("该活动了!")
            self.lbl_sedentary_sub.setStyleSheet("font-size: 10px; color: #f59e0b; font-weight: 600;")
        else:
            self.lbl_sedentary_sub.setText("久坐提醒")
            self.lbl_sedentary_sub.setStyleSheet("font-size: 10px; color: #64748b;")
