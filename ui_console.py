from PyQt6.QtCore import Qt, pyqtSignal, QPoint
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QLineEdit, QStackedWidget, QFrame
)
from PyQt6.QtGui import QColor

from ui_components import (
    DARK_STYLE, CardContainer, SwitchToggle, ThinProgressBar, ModernSlider
)


class ConsoleFlyout(QWidget):
    """
    320px 极简工位桌面中控台悬浮窗
    包含 Main View 与 Settings View 视图切换
    """
    # 挂灯信号
    light_power_changed = pyqtSignal(bool)
    light_brightness_changed = pyqtSignal(int)
    light_temp_changed = pyqtSignal(int)
    light_scene_selected = pyqtSignal(int, int)

    # 番茄钟与健康信号
    pomodoro_toggled = pyqtSignal()
    water_drunk = pyqtSignal()

    # 配置保存信号
    settings_saved = pyqtSignal(dict)

    def __init__(self, config_manager, parent=None):
        super().__init__(parent)
        self.cfg = config_manager
        
        # 窗口标志：无边框悬浮弹窗
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.Tool |
            Qt.WindowType.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setFixedWidth(320)
        self.setStyleSheet(DARK_STYLE)

        self._init_ui()
        self._load_config_to_ui()

    def _init_ui(self):
        # 根布局
        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(8, 8, 8, 8)

        # 外层深色主卡片容器
        self.container = QWidget(self)
        self.container.setObjectName("FlyoutContainer")
        self.container.setStyleSheet("""
            QWidget#FlyoutContainer {
                background-color: #111317;
                border: 1px solid rgba(255, 255, 255, 0.08);
                border-radius: 16px;
            }
        """)

        container_layout = QVBoxLayout(self.container)
        container_layout.setContentsMargins(14, 14, 14, 14)
        container_layout.setSpacing(12)

        # 1. 顶部 Header (在场状态指示灯 + 设置切换齿轮)
        header_layout = QHBoxLayout()
        header_layout.setContentsMargins(0, 0, 0, 0)

        # 左侧手机在位指示
        presence_box = QHBoxLayout()
        presence_box.setSpacing(8)
        self.status_dot = QLabel("●")
        self.status_dot.setStyleSheet("color: #10b981; font-size: 14px;")
        self.status_text = QLabel("工位在线")
        self.status_text.setStyleSheet("color: #cbd5e1; font-size: 12px; font-weight: 500;")
        presence_box.addWidget(self.status_dot)
        presence_box.addWidget(self.status_text)
        header_layout.addLayout(presence_box)

        header_layout.addStretch()

        # 右侧齿轮/返回按钮
        self.btn_gear = QPushButton("⚙️")
        self.btn_gear.setProperty("class", "icon-btn")
        self.btn_gear.setFixedSize(26, 26)
        self.btn_gear.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_gear.setToolTip("设置")
        self.btn_gear.clicked.connect(self._toggle_view)
        header_layout.addWidget(self.btn_gear)

        container_layout.addLayout(header_layout)

        # 2. 页面堆栈容器 (Main View 与 Settings View)
        self.stack = QStackedWidget(self)
        self.main_view = self._build_main_view()
        self.settings_view = self._build_settings_view()

        self.stack.addWidget(self.main_view)
        self.stack.addWidget(self.settings_view)
        self.stack.setCurrentIndex(0)

        container_layout.addWidget(self.stack)
        root_layout.addWidget(self.container)

    # ================= 主面板视图 =================
    def _build_main_view(self) -> QWidget:
        view = QWidget()
        layout = QVBoxLayout(view)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        # 1. 屏幕挂灯卡片
        card_light = CardContainer()
        c1_layout = QVBoxLayout(card_light)
        c1_layout.setContentsMargins(12, 10, 12, 10)
        c1_layout.setSpacing(8)

        # 顶栏：标题 + 开关
        c1_header = QHBoxLayout()
        lbl_light_title = QLabel("屏幕挂灯")
        lbl_light_title.setStyleSheet("font-size: 12px; font-weight: 600; color: #f1f5f9;")
        self.light_switch = SwitchToggle(checked=True)
        self.light_switch.toggled.connect(self.light_power_changed.emit)

        c1_header.addWidget(lbl_light_title)
        c1_header.addStretch()
        c1_header.addWidget(self.light_switch)
        c1_layout.addLayout(c1_header)

        # 亮度滑块行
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

        # 色温滑块行 (步进 100K)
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

        # 2. 外设电量卡片 (单栏横向整合)
        card_bt = CardContainer()
        c2_layout = QVBoxLayout(card_bt)
        c2_layout.setContentsMargins(12, 10, 12, 10)
        c2_layout.setSpacing(6)

        lbl_bt_title = QLabel("外设电量")
        lbl_bt_title.setStyleSheet("font-size: 12px; font-weight: 600; color: #f1f5f9;")
        c2_layout.addWidget(lbl_bt_title)

        self.bt_row_layout = QHBoxLayout()
        self.bt_row_layout.setContentsMargins(0, 0, 0, 0)
        self.lbl_kb = QLabel("⌨️ 85%")
        self.lbl_mouse = QLabel("🖱️ 60%")
        self.lbl_headset = QLabel("🎧 18%")
        for lbl in (self.lbl_kb, self.lbl_mouse, self.lbl_headset):
            lbl.setStyleSheet("font-size: 12px; font-family: Consolas, monospace; color: #e2e8f0;")

        sep1 = QLabel("|")
        sep1.setStyleSheet("color: rgba(255, 255, 255, 0.15); font-size: 11px;")
        sep2 = QLabel("|")
        sep2.setStyleSheet("color: rgba(255, 255, 255, 0.15); font-size: 11px;")

        self.bt_row_layout.addWidget(self.lbl_kb)
        self.bt_row_layout.addStretch()
        self.bt_row_layout.addWidget(sep1)
        self.bt_row_layout.addStretch()
        self.bt_row_layout.addWidget(self.lbl_mouse)
        self.bt_row_layout.addStretch()
        self.bt_row_layout.addWidget(sep2)
        self.bt_row_layout.addStretch()
        self.bt_row_layout.addWidget(self.lbl_headset)

        c2_layout.addLayout(self.bt_row_layout)
        layout.addWidget(card_bt)

        # 3. 计算服务器卡片 (CPU, GPU, RAM)
        card_server = CardContainer()
        c3_layout = QVBoxLayout(card_server)
        c3_layout.setContentsMargins(12, 10, 12, 10)
        c3_layout.setSpacing(8)

        c3_header = QHBoxLayout()
        lbl_svr_title = QLabel("计算服务器")
        lbl_svr_title.setStyleSheet("font-size: 12px; font-weight: 600; color: #f1f5f9;")
        self.lbl_latency = QLabel("● 2ms")
        self.lbl_latency.setStyleSheet("font-size: 11px; font-family: Consolas, monospace; color: #10b981;")

        c3_header.addWidget(lbl_svr_title)
        c3_header.addStretch()
        c3_header.addWidget(self.lbl_latency)
        c3_layout.addLayout(c3_header)

        # CPU, GPU, RAM 三列
        metrics_box = QHBoxLayout()
        metrics_box.setSpacing(10)

        # CPU
        col_cpu = QVBoxLayout()
        col_cpu.setSpacing(3)
        cpu_header = QHBoxLayout()
        lbl_c = QLabel("CPU")
        lbl_c.setStyleSheet("font-size: 11px; color: #94a3b8;")
        self.lbl_cpu_val = QLabel("38%")
        self.lbl_cpu_val.setStyleSheet("font-size: 11px; font-family: Consolas, monospace; color: #cbd5e1;")
        cpu_header.addWidget(lbl_c)
        cpu_header.addStretch()
        cpu_header.addWidget(self.lbl_cpu_val)
        self.bar_cpu = ThinProgressBar("#e2e8f0")
        self.bar_cpu.setValue(38)
        col_cpu.addLayout(cpu_header)
        col_cpu.addWidget(self.bar_cpu)

        # GPU
        col_gpu = QVBoxLayout()
        col_gpu.setSpacing(3)
        gpu_header = QHBoxLayout()
        lbl_g = QLabel("GPU")
        lbl_g.setStyleSheet("font-size: 11px; color: #94a3b8;")
        self.lbl_gpu_val = QLabel("82%")
        self.lbl_gpu_val.setStyleSheet("font-size: 11px; font-family: Consolas, monospace; color: #c084fc; font-weight: 500;")
        gpu_header.addWidget(lbl_g)
        gpu_header.addStretch()
        gpu_header.addWidget(self.lbl_gpu_val)
        self.bar_gpu = ThinProgressBar("#c084fc")
        self.bar_gpu.setValue(82)
        col_gpu.addLayout(gpu_header)
        col_gpu.addWidget(self.bar_gpu)

        # RAM
        col_ram = QVBoxLayout()
        col_ram.setSpacing(3)
        ram_header = QHBoxLayout()
        lbl_r = QLabel("RAM")
        lbl_r.setStyleSheet("font-size: 11px; color: #94a3b8;")
        self.lbl_ram_val = QLabel("45%")
        self.lbl_ram_val.setStyleSheet("font-size: 11px; font-family: Consolas, monospace; color: #cbd5e1;")
        ram_header.addWidget(lbl_r)
        ram_header.addStretch()
        ram_header.addWidget(self.lbl_ram_val)
        self.bar_ram = ThinProgressBar("#e2e8f0")
        self.bar_ram.setValue(45)
        col_ram.addLayout(ram_header)
        col_ram.addWidget(self.bar_ram)

        metrics_box.addLayout(col_cpu)
        metrics_box.addLayout(col_gpu)
        metrics_box.addLayout(col_ram)
        c3_layout.addLayout(metrics_box)

        layout.addWidget(card_server)

        # 4. 定时提醒卡片 (番茄钟 & 久坐喝水)
        card_timer = CardContainer()
        c4_layout = QVBoxLayout(card_timer)
        c4_layout.setContentsMargins(12, 10, 12, 10)
        c4_layout.setSpacing(6)

        lbl_timer_title = QLabel("定时提醒")
        lbl_timer_title.setStyleSheet("font-size: 12px; font-weight: 600; color: #f1f5f9;")
        c4_layout.addWidget(lbl_timer_title)

        timer_row = QHBoxLayout()
        timer_row.setContentsMargins(0, 0, 0, 0)

        # 番茄钟部分
        pomo_box = QHBoxLayout()
        pomo_box.setSpacing(6)
        self.btn_pomo = QPushButton("🍅")
        self.btn_pomo.setFixedSize(26, 26)
        self.btn_pomo.setStyleSheet("background: rgba(244, 63, 94, 0.15); border: none; border-radius: 6px; font-size: 13px;")
        self.btn_pomo.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_pomo.clicked.connect(self.pomodoro_toggled.emit)

        pomo_text_box = QVBoxLayout()
        pomo_text_box.setSpacing(0)
        self.lbl_pomo_time = QLabel("25:00")
        self.lbl_pomo_time.setStyleSheet("font-size: 12px; font-family: Consolas, monospace; font-weight: 600; color: #f8fafc;")
        self.lbl_pomo_sub = QLabel("点击计时")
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

        # 久坐与喝水关怀
        health_box = QHBoxLayout()
        health_box.setSpacing(6)
        health_text_box = QVBoxLayout()
        health_text_box.setSpacing(0)
        self.lbl_sedentary_val = QLabel("42 / 50m")
        self.lbl_sedentary_val.setStyleSheet("font-size: 12px; font-family: Consolas, monospace; color: #cbd5e1;")
        self.lbl_sedentary_sub = QLabel("久坐提醒")
        self.lbl_sedentary_sub.setStyleSheet("font-size: 10px; color: #64748b;")
        health_text_box.addWidget(self.lbl_sedentary_val)
        health_text_box.addWidget(self.lbl_sedentary_sub)

        self.btn_water = QPushButton("💧")
        self.btn_water.setFixedSize(26, 26)
        self.btn_water.setStyleSheet("background: rgba(59, 130, 246, 0.15); border: none; border-radius: 6px; font-size: 13px;")
        self.btn_water.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_water.setToolTip("记录喝水并重置久坐")
        self.btn_water.clicked.connect(self.water_drunk.emit)

        health_box.addLayout(health_text_box)
        health_box.addWidget(self.btn_water)
        timer_row.addLayout(health_box)

        c4_layout.addLayout(timer_row)
        layout.addWidget(card_timer)

        return view

    # ================= 极简设置页视图 =================
    def _build_settings_view(self) -> QWidget:
        view = QWidget()
        layout = QVBoxLayout(view)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        # 1. 手机在场判定设置
        card_p = CardContainer()
        cp_layout = QVBoxLayout(card_p)
        cp_layout.setContentsMargins(10, 8, 10, 8)
        cp_layout.setSpacing(6)
        lbl_p_title = QLabel("📱 手机在场判定")
        lbl_p_title.setStyleSheet("font-size: 11px; font-weight: 600; color: #e2e8f0;")
        cp_layout.addWidget(lbl_p_title)

        self.in_phone_ip = QLineEdit()
        self.in_phone_ip.setPlaceholderText("手机局域网 IP (如 192.168.31.50)")
        self.in_phone_bt = QLineEdit()
        self.in_phone_bt.setPlaceholderText("手机蓝牙名称 (如 iPhone)")
        self.in_away_timeout = QLineEdit()
        self.in_away_timeout.setPlaceholderText("离座超时 (秒, 如 180)")
        cp_layout.addWidget(self.in_phone_ip)
        cp_layout.addWidget(self.in_phone_bt)
        cp_layout.addWidget(self.in_away_timeout)
        layout.addWidget(card_p)

        # 2. 计算服务器设置
        card_s = CardContainer()
        cs_layout = QVBoxLayout(card_s)
        cs_layout.setContentsMargins(10, 8, 10, 8)
        cs_layout.setSpacing(6)
        lbl_s_title = QLabel("🖥️ 计算服务器配置")
        lbl_s_title.setStyleSheet("font-size: 11px; font-weight: 600; color: #e2e8f0;")
        cs_layout.addWidget(lbl_s_title)

        self.in_svr_host = QLineEdit()
        self.in_svr_host.setPlaceholderText("服务器 IP / 域名")
        self.in_svr_user = QLineEdit()
        self.in_svr_user.setPlaceholderText("SSH 用户名")
        self.in_svr_port = QLineEdit()
        self.in_svr_port.setPlaceholderText("SSH 端口 (默认 22)")
        self.in_svr_key = QLineEdit()
        self.in_svr_key.setPlaceholderText("私钥路径 (留空则使用密码)")

        cs_layout.addWidget(self.in_svr_host)
        cs_layout.addWidget(self.in_svr_user)
        cs_layout.addWidget(self.in_svr_port)
        cs_layout.addWidget(self.in_svr_key)
        layout.addWidget(card_s)

        # 3. 挂灯与提醒设置
        card_l = CardContainer()
        cl_layout = QVBoxLayout(card_l)
        cl_layout.setContentsMargins(10, 8, 10, 8)
        cl_layout.setSpacing(6)
        lbl_l_title = QLabel("💡 挂灯与定时偏好")
        lbl_l_title.setStyleSheet("font-size: 11px; font-weight: 600; color: #e2e8f0;")
        cl_layout.addWidget(lbl_l_title)

        self.in_lamp_ip = QLineEdit()
        self.in_lamp_ip.setPlaceholderText("挂灯局域网 IP")
        self.in_lamp_token = QLineEdit()
        self.in_lamp_token.setPlaceholderText("挂灯 32 位 Token")
        self.in_pomo_mins = QLineEdit()
        self.in_pomo_mins.setPlaceholderText("番茄时长 (分钟)")
        self.in_sed_mins = QLineEdit()
        self.in_sed_mins.setPlaceholderText("久坐提醒 (分钟)")

        cl_layout.addWidget(self.in_lamp_ip)
        cl_layout.addWidget(self.in_lamp_token)
        cl_layout.addWidget(self.in_pomo_mins)
        cl_layout.addWidget(self.in_sed_mins)
        layout.addWidget(card_l)

        # 保存并返回大按钮
        btn_save = QPushButton("保存并返回")
        btn_save.setProperty("class", "primary-btn")
        btn_save.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_save.clicked.connect(self._save_and_return)
        layout.addWidget(btn_save)

        return view

    # ================= 状态响应与槽函数 =================
    def _toggle_view(self):
        if self.stack.currentIndex() == 0:
            self.stack.setCurrentIndex(1)
            self.btn_gear.setText("✕")
            self.btn_gear.setToolTip("返回")
        else:
            self.stack.setCurrentIndex(0)
            self.btn_gear.setText("⚙️")
            self.btn_gear.setToolTip("设置")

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
        # 挂灯初值
        bri = self.cfg.get("lightbar", "current_brightness", 85)
        temp = self.cfg.get("lightbar", "current_temp", 5000)
        power = self.cfg.get("lightbar", "is_on", True)
        self.slider_bri.setValue(bri)
        self.slider_temp.setValue(temp)
        self.light_switch.setChecked(power)
        self.lbl_bri_val.setText(f"{bri}%")
        self.lbl_temp_val.setText(f"{temp}K")

        # 设置页表单
        self.in_phone_ip.setText(self.cfg.get("presence", "phone_ip", "192.168.31.50"))
        self.in_phone_bt.setText(self.cfg.get("presence", "phone_bt_name", "iPhone"))
        self.in_away_timeout.setText(str(self.cfg.get("presence", "away_timeout_seconds", 180)))

        self.in_svr_host.setText(self.cfg.get("server", "host", "192.168.31.100"))
        self.in_svr_user.setText(self.cfg.get("server", "username", "shuxuan"))
        self.in_svr_port.setText(str(self.cfg.get("server", "port", 22)))
        self.in_svr_key.setText(self.cfg.get("server", "key_path", ""))

        self.in_lamp_ip.setText(self.cfg.get("lightbar", "ip", "192.168.31.200"))
        self.in_lamp_token.setText(self.cfg.get("lightbar", "token", ""))
        self.in_pomo_mins.setText(str(self.cfg.get("timer", "pomodoro_minutes", 25)))
        self.in_sed_mins.setText(str(self.cfg.get("timer", "sedentary_reminder_minutes", 50)))

    def _save_and_return(self):
        data = {
            "presence": {
                "phone_ip": self.in_phone_ip.text().strip(),
                "phone_bt_name": self.in_phone_bt.text().strip(),
                "away_timeout_seconds": int(self.in_away_timeout.text().strip() or "180")
            },
            "server": {
                "host": self.in_svr_host.text().strip(),
                "username": self.in_svr_user.text().strip(),
                "port": int(self.in_svr_port.text().strip() or "22"),
                "key_path": self.in_svr_key.text().strip()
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

    # ================= 外部状态刷新接口 =================
    def update_presence(self, is_present: bool):
        if is_present:
            self.status_dot.setText("●")
            self.status_dot.setStyleSheet("color: #10b981; font-size: 14px;")
            self.status_text.setText("工位在线")
        else:
            self.status_dot.setText("●")
            self.status_dot.setStyleSheet("color: #64748b; font-size: 14px;")
            self.status_text.setText("已离座")

    def update_bluetooth_devices(self, devices: list):
        if not devices:
            return
        # 提取或匹配 键盘、鼠标、耳机
        kb_text = "⌨️ --"
        mouse_text = "🖱️ --"
        headset_text = "🎧 --"
        headset_warn = False

        for d in devices:
            cat = d.get("type", "other")
            bat = d.get("battery", 100)
            if cat == "keyboard" and kb_text == "⌨️ --":
                kb_text = f"⌨️ {bat}%"
            elif cat == "mouse" and mouse_text == "🖱️ --":
                mouse_text = f"🖱️ {bat}%"
            elif cat == "headset" and headset_text == "🎧 --":
                headset_text = f"🎧 {bat}%"
                if bat <= 20:
                    headset_warn = True

        self.lbl_kb.setText(kb_text)
        self.lbl_mouse.setText(mouse_text)
        self.lbl_headset.setText(headset_text)
        if headset_warn:
            self.lbl_headset.setStyleSheet("font-size: 12px; font-family: Consolas, monospace; color: #f59e0b; font-weight: 600;")
        else:
            self.lbl_headset.setStyleSheet("font-size: 12px; font-family: Consolas, monospace; color: #e2e8f0;")

    def update_server_metrics(self, data: dict):
        online = data.get("online", False)
        lat = data.get("latency_ms", 0)
        cpu = data.get("cpu", 0)
        gpu = data.get("gpu", 0)
        ram = data.get("ram", 0)

        if online:
            self.lbl_latency.setText(f"● {lat}ms")
            self.lbl_latency.setStyleSheet("font-size: 11px; font-family: Consolas, monospace; color: #10b981;")
        else:
            self.lbl_latency.setText("● 离线")
            self.lbl_latency.setStyleSheet("font-size: 11px; font-family: Consolas, monospace; color: #f43f5e;")

        self.lbl_cpu_val.setText(f"{cpu}%")
        self.bar_cpu.setValue(cpu)
        self.lbl_gpu_val.setText(f"{gpu}%")
        self.bar_gpu.setValue(gpu)
        self.lbl_ram_val.setText(f"{ram}%")
        self.bar_ram.setValue(ram)

    def update_pomodoro(self, remaining_sec: int, time_str: str, running: bool):
        self.lbl_pomo_time.setText(time_str)
        if running:
            self.lbl_pomo_sub.setText("进行中...")
            self.lbl_pomo_sub.setStyleSheet("font-size: 10px; color: #f43f5e;")
        else:
            self.lbl_pomo_sub.setText("点击计时")
            self.lbl_pomo_sub.setStyleSheet("font-size: 10px; color: #64748b;")

    def update_health(self, active_mins: int, target_mins: int):
        self.lbl_sedentary_val.setText(f"{active_mins} / {target_mins}m")
        if active_mins >= target_mins:
            self.lbl_sedentary_sub.setText("该活动了!")
            self.lbl_sedentary_sub.setStyleSheet("font-size: 10px; color: #f59e0b; font-weight: 600;")
        else:
            self.lbl_sedentary_sub.setText("久坐提醒")
            self.lbl_sedentary_sub.setStyleSheet("font-size: 10px; color: #64748b;")

    def position_near_tray(self, tray_geom):
        """将悬浮卡片吸附在右下角任务栏托盘正上方"""
        margin = 12
        x = tray_geom.x() + (tray_geom.width() - self.width()) // 2
        y = tray_geom.y() - self.height() - margin
        # 边界保护
        screen = self.screen().availableGeometry()
        if x + self.width() > screen.right():
            x = screen.right() - self.width() - margin
        if x < screen.left():
            x = screen.left() + margin
        if y < screen.top():
            y = screen.bottom() - self.height() - 48
        self.move(x, y)
