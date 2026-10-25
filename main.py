import os
import sys
import gc
import ctypes
import winreg

# 1. 显式设置 Windows 原生 AppUserModelID
APP_ID = "Shuxuan.LabDeskConsole.App"
try:
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
except Exception:
    pass

from PyQt6.QtCore import Qt, QTimer, QPointF, QRectF
from PyQt6.QtWidgets import QApplication, QSystemTrayIcon, QMenu
from PyQt6.QtGui import QIcon, QPainter, QColor, QPen, QBrush, QAction, QPixmap, QPainterPath

from config_manager import ConfigManager
from device_lightbar import Mijia1SLight
from monitor_bluetooth import BluetoothBatteryMonitor
from presence_detector import PresenceDetector
from timer_manager import TimerManager
from ui_console import ConsoleFlyout
from register_shortcut import register_app_shortcut
from monitors_automation import WindowsSessionMonitor, FullscreenMonitor, CameraMonitor

APP_NAME = "LabDeskConsole"
REG_RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def get_autostart_status() -> bool:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_RUN_KEY, 0, winreg.KEY_READ) as key:
            winreg.QueryValueEx(key, APP_NAME)
            return True
    except FileNotFoundError:
        return False
    except Exception:
        return False


def set_autostart(enable: bool):
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            if enable:
                base_dir = os.path.dirname(os.path.abspath(__file__))
                vbs_path = os.path.join(base_dir, "start_silent.vbs")
                cmd = f'wscript.exe "{vbs_path}"'
                winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, cmd)
            else:
                try:
                    winreg.DeleteValue(key, APP_NAME)
                except FileNotFoundError:
                    pass
    except Exception:
        pass


def create_tray_icon(is_present: bool = True, light_on: bool = True) -> QIcon:
    """动态生成具有工位在线/挂灯状态的高清矢量托盘图标 (64x64 超采样抗锯齿)"""
    size = 64
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)

    p = QPainter(pixmap)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)

    scale = size / 64.0

    # 1. 挂灯下射光锥 (Illumination Cone)
    if light_on:
        p.setPen(Qt.PenStyle.NoPen)
        cone_path = QPainterPath()
        cone_path.moveTo(22 * scale, 16 * scale)
        cone_path.lineTo(42 * scale, 16 * scale)
        cone_path.lineTo(52 * scale, 48 * scale)
        cone_path.lineTo(12 * scale, 48 * scale)
        cone_path.closeSubpath()
        p.fillPath(cone_path, QBrush(QColor(245, 158, 11, 45)))

    # 2. 显示器屏幕 (Monitor Screen)
    screen_rect = QRectF(8 * scale, 18 * scale, 48 * scale, 34 * scale)
    p.setPen(QPen(QColor("#94a3b8"), 2.2 * scale))
    p.setBrush(QBrush(QColor("#0f172a")))
    p.drawRoundedRect(screen_rect, 5 * scale, 5 * scale)

    # 显示器底部极简底座
    stand_rect = QRectF(22 * scale, 54 * scale, 20 * scale, 2.5 * scale)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QBrush(QColor("#64748b")))
    p.drawRoundedRect(stand_rect, 1.2 * scale, 1.2 * scale)
    p.drawRect(QRectF(29 * scale, 52 * scale, 6 * scale, 2.5 * scale))

    # 3. 屏幕挂灯本体 (Screen Light Bar)
    p.setBrush(QBrush(QColor("#475569")))
    p.drawRoundedRect(QRectF(28 * scale, 12 * scale, 8 * scale, 8 * scale), 2 * scale, 2 * scale)

    bar_rect = QRectF(6 * scale, 10 * scale, 52 * scale, 6.5 * scale)
    if light_on:
        p.setBrush(QBrush(QColor("#f59e0b")))
        p.setPen(QPen(QColor("#d97706"), 0.8 * scale))
        p.drawRoundedRect(bar_rect, 3.25 * scale, 3.25 * scale)

        p.setBrush(QBrush(QColor("#ffffff")))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawRoundedRect(QRectF(9 * scale, 11.5 * scale, 46 * scale, 3.5 * scale), 1.75 * scale, 1.75 * scale)
    else:
        p.setBrush(QBrush(QColor("#475569")))
        p.setPen(QPen(QColor("#334155"), 0.8 * scale))
        p.drawRoundedRect(bar_rect, 3.25 * scale, 3.25 * scale)

    # 4. 右下角工位感知指示徽标
    dot_center = QPointF(51 * scale, 48 * scale)
    dot_radius = 6.5 * scale

    p.setPen(QPen(QColor("#0f172a"), 2.2 * scale))
    if is_present:
        p.setBrush(QBrush(QColor("#10b981")))
    else:
        p.setBrush(QBrush(QColor("#64748b")))
    p.drawEllipse(dot_center, dot_radius, dot_radius)

    p.end()
    return QIcon(pixmap)


class LabDeskApp:
    def __init__(self):
        base_dir = os.path.dirname(os.path.abspath(__file__))
        config_path = os.path.join(base_dir, "config.json")
        self.cfg = ConfigManager(config_path)

        # 确保快捷方式就绪
        register_app_shortcut()

        # 加载定制高清应用图标
        self.ico_path = os.path.join(base_dir, "app_icon.ico")
        self.png_path = os.path.join(base_dir, "app_icon.png")
        self.app_icon = QIcon(self.ico_path)

        # 硬件与监控服务
        self.light = Mijia1SLight(
            ip=self.cfg.get("lightbar", "ip", "192.168.1.237"),
            token=self.cfg.get("lightbar", "token", "09b3e686cec1bdb29dd6baa842ded2a0"),
            did=self.cfg.get("lightbar", "did", "976172954"),
            initial_on=self.cfg.get("lightbar", "is_on", True),
            initial_bri=self.cfg.get("lightbar", "current_brightness", 85),
            initial_temp=self.cfg.get("lightbar", "current_temp", 5000)
        )

        self.bt_monitor = BluetoothBatteryMonitor(
            check_interval_seconds=self.cfg.get("bluetooth", "check_interval_seconds", 300)
        )

        self.presence = PresenceDetector(
            phone_ip=self.cfg.get("presence", "phone_ip", "192.168.31.50"),
            phone_bt_name=self.cfg.get("presence", "phone_bt_name", "iPhone"),
            check_interval=self.cfg.get("presence", "check_interval_seconds", 15),
            away_timeout=self.cfg.get("presence", "away_timeout_seconds", 180)
        )

        self.timer_mgr = TimerManager(
            pomodoro_minutes=self.cfg.get("timer", "pomodoro_minutes", 25),
            sedentary_minutes=self.cfg.get("timer", "sedentary_reminder_minutes", 50)
        )

        # 状态备份（用于联动恢复）
        self.was_on_before_lock = self.light.power
        self.brightness_before_lock = self.light.brightness
        self.pre_game_brightness = None
        self.pre_camera_was_on = False
        self.pre_camera_brightness = None

        # 智能联动监控服务 (锁屏/全屏/摄像头)
        self.session_monitor = WindowsSessionMonitor(
            on_lock=self._on_screen_lock,
            on_unlock=self._on_screen_unlock
        )
        self.fullscreen_monitor = FullscreenMonitor(
            on_enter_fullscreen=self._on_fullscreen_enter,
            on_exit_fullscreen=self._on_fullscreen_exit
        )
        self.camera_monitor = CameraMonitor(
            on_camera_on=self._on_camera_activated,
            on_camera_off=self._on_camera_deactivated
        )

        # 悬浮中控台
        self.flyout = ConsoleFlyout(self.cfg)
        self.flyout.setWindowTitle("工位中控台")
        self.flyout.setWindowIcon(self.app_icon)
        self._bind_events()

        # 任务栏托盘
        self.tray_icon = QSystemTrayIcon()
        self.tray_icon.setIcon(create_tray_icon(is_present=True, light_on=self.light.power))
        self.tray_icon.setToolTip("工位中控台 (Lab Desk Console)")
        self.tray_icon.activated.connect(self._on_tray_activated)

        self._build_tray_menu()
        self.tray_icon.show()

        # 启动后台异步监控
        self.bt_monitor.start()
        self.presence.start()
        self.timer_mgr.start()
        self.session_monitor.start()
        self.fullscreen_monitor.start()
        self.camera_monitor.start()

        # 回收初始化内存
        gc.collect()

    def _bind_events(self):
        # 挂灯交互
        self.flyout.light_power_changed.connect(self._on_light_power)
        self.flyout.light_brightness_changed.connect(self._on_light_brightness)
        self.flyout.light_temp_changed.connect(self._on_light_temp)
        self.flyout.light_scene_selected.connect(self._on_light_scene)

        # 番茄钟与健康
        self.flyout.pomodoro_toggled.connect(self.timer_mgr.toggle_pomodoro)
        self.flyout.water_drunk.connect(self._on_water_drunk)
        self.timer_mgr.pomo_tick.connect(self.flyout.update_pomodoro)
        self.timer_mgr.pomo_finished.connect(self._notify_pomo_finished)
        self.timer_mgr.health_tick.connect(self.flyout.update_health)
        self.timer_mgr.sedentary_alert.connect(self._notify_sedentary)

        # 设置保存
        self.flyout.settings_saved.connect(self._on_settings_saved)

        # 硬件状态同步
        self.light.set_state_change_callback(self._on_light_hardware_changed)

        # 异步监控回调
        self.bt_monitor.set_callback(lambda data: QTimer.singleShot(0, lambda: self.flyout.update_bluetooth_dict(data)))
        self.presence.set_callback(self._on_presence_changed)

    def _build_tray_menu(self):
        menu = QMenu()
        menu.setStyleSheet("""
            QMenu {
                background-color: #1a1d24;
                border: 1px solid rgba(255, 255, 255, 0.1);
                border-radius: 8px;
                color: #e2e8f0;
                padding: 4px;
            }
            QMenu::item {
                padding: 6px 20px;
                border-radius: 4px;
            }
            QMenu::item:selected {
                background-color: #2563eb;
                color: #ffffff;
            }
        """)

        act_show = QAction("打开中控台", menu)
        act_show.triggered.connect(self.flyout.smooth_show)
        menu.addAction(act_show)

        menu.addSeparator()

        self.act_power = QAction("关灯" if self.light.power else "开灯", menu)
        self.act_power.triggered.connect(self.light.toggle)
        menu.addAction(self.act_power)

        menu.addSeparator()

        self.act_autostart = QAction("开机自启动", menu)
        self.act_autostart.setCheckable(True)
        self.act_autostart.setChecked(get_autostart_status())
        self.act_autostart.triggered.connect(lambda c: set_autostart(c))
        menu.addAction(self.act_autostart)

        act_quit = QAction("退出中控台", menu)
        act_quit.triggered.connect(self._quit_app)
        menu.addAction(act_quit)

        self.tray_icon.setContextMenu(menu)

    def _on_tray_activated(self, reason):
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            if self.flyout.isVisible():
                self.flyout.smooth_hide()
            else:
                self.flyout.smooth_show()

    def _on_light_power(self, on: bool):
        self.light.set_power(on)
        self.cfg.set("lightbar", "is_on", on, immediate_save=True)
        self._update_tray_icon()

    def _on_light_brightness(self, bri: int):
        self.light.set_brightness(bri)
        self.cfg.set("lightbar", "current_brightness", bri)

    def _on_light_temp(self, temp: int):
        self.light.set_color_temp(temp)
        self.cfg.set("lightbar", "current_temp", temp)

    def _on_light_scene(self, bri: int, temp: int):
        self.light.set_scene(bri, temp)
        self.cfg.set("lightbar", "current_brightness", bri)
        self.cfg.set("lightbar", "current_temp", temp)
        self._update_tray_icon()

    def _on_light_hardware_changed(self, power: bool, bri: int, temp: int):
        self.cfg.set("lightbar", "is_on", power)
        self.cfg.set("lightbar", "current_brightness", bri)
        self.cfg.set("lightbar", "current_temp", temp)
        self._update_tray_icon()

    def _update_tray_icon(self):
        self.tray_icon.setIcon(create_tray_icon(
            is_present=self.presence.is_present,
            light_on=self.light.power
        ))
        if hasattr(self, "act_power"):
            self.act_power.setText("关灯" if self.light.power else "开灯")

    # ================= 智能自动化联动核心 =================

    def _on_screen_lock(self):
        """Win+L 锁屏或系统休眠"""
        self.fullscreen_monitor.set_locked(True)
        if self.cfg.get("automation", "screen_lock_sync", True):
            self.was_on_before_lock = self.light.power
            self.brightness_before_lock = self.light.brightness
            if self.light.power:
                self.light.set_power(False)
                self._update_tray_icon()

    def _on_screen_unlock(self):
        """系统解锁或睡眠唤醒"""
        self.fullscreen_monitor.set_locked(False)
        if self.cfg.get("automation", "screen_lock_sync", True):
            if getattr(self, "was_on_before_lock", True):
                self.light.set_power(True)
                if hasattr(self, "brightness_before_lock") and self.brightness_before_lock is not None:
                    self.light.set_brightness(self.brightness_before_lock)
                self._update_tray_icon()

    def _on_fullscreen_enter(self):
        """全屏游戏或观影沉浸模式"""
        if self.fullscreen_monitor.is_session_locked:
            return
        if not self.cfg.get("automation", "fullscreen_game_sync", True):
            return
        if self.camera_monitor.is_camera_active:
            return
        # 原本就是关灯状态时，绝不擅自开灯
        if not self.light.power:
            return

        self.pre_game_brightness = self.light.brightness
        dim_val = self.cfg.get("automation", "fullscreen_dim_brightness", 25)
        self.light.set_brightness(dim_val)
        self.tray_icon.showMessage(
            "全屏沉浸模式",
            f"检测到全屏应用，挂灯已自动压暗至 {dim_val}%。",
            self.app_icon,
            2500
        )

    def _on_fullscreen_exit(self):
        """退出全屏状态"""
        if self.cfg.get("automation", "fullscreen_game_sync", True) and hasattr(self, "pre_game_brightness") and self.pre_game_brightness is not None:
            if self.light.power:
                self.light.set_brightness(self.pre_game_brightness)
                self.tray_icon.showMessage(
                    "退出沉浸模式",
                    f"已恢复全屏前亮度 ({self.pre_game_brightness}%)。",
                    self.app_icon,
                    2000
                )
            self.pre_game_brightness = None

    def _on_camera_activated(self):
        """检测到摄像头开启（视频会议/通话）"""
        if self.cfg.get("automation", "camera_sync", True):
            self.pre_camera_was_on = self.light.power
            self.pre_camera_brightness = self.light.brightness
            fill_val = self.cfg.get("automation", "camera_fill_brightness", 100)
            if not self.light.power:
                self.light.set_power(True)
            self.light.set_brightness(fill_val)
            self.tray_icon.showMessage(
                "视频会议补光",
                f"检测到摄像头已启动，挂灯已自动切换为 {fill_val}% 补光。",
                self.app_icon,
                2500
            )
            self._update_tray_icon()

    def _on_camera_deactivated(self):
        """摄像头关闭"""
        if self.cfg.get("automation", "camera_sync", True) and hasattr(self, "pre_camera_brightness") and self.pre_camera_brightness is not None:
            if not getattr(self, "pre_camera_was_on", True):
                self.light.set_power(False)
            else:
                self.light.set_brightness(self.pre_camera_brightness)
            self.pre_camera_brightness = None
            self.tray_icon.showMessage(
                "退出会议补光",
                "摄像头已关闭，挂灯已恢复日常照明。",
                self.app_icon,
                2000
            )
            self._update_tray_icon()

    def _on_presence_changed(self, is_present: bool):
        QTimer.singleShot(0, lambda: self.flyout.update_presence(is_present))
        self.timer_mgr.set_presence(is_present)
        self._update_tray_icon()

        auto_light = self.cfg.get("automation", "presence_auto_light", True)
        if not is_present and auto_light:
            if self.light.power:
                self.light.set_power(False)
                self.tray_icon.showMessage(
                    "工位状态感知",
                    "检测到手机已离座，屏幕挂灯已自动熄灭。",
                    self.app_icon,
                    2500
                )
                self._update_tray_icon()
        elif is_present and auto_light:
            if not self.light.power:
                self.light.set_power(True)
                self.tray_icon.showMessage(
                    "欢迎回到工位",
                    "检测到手机归位，屏幕挂灯已自动点亮。",
                    self.app_icon,
                    2500
                )
                self._update_tray_icon()

    def _on_water_drunk(self):
        self.timer_mgr.drink_water()
        self.tray_icon.showMessage(
            "健康打卡",
            "已记录喝水！久坐专注时长已重置。",
            self.app_icon,
            2000
        )

    def _notify_pomo_finished(self):
        self.tray_icon.showMessage(
            "番茄钟完成！",
            "专注时钟已结束，建议起立活动放松 5 分钟。",
            self.app_icon,
            4000
        )

    def _notify_sedentary(self):
        self.tray_icon.showMessage(
            "久坐关怀提醒",
            "你已连续在工位专注工作 50 分钟，喝口水、放松一下双眼吧！",
            self.app_icon,
            4000
        )

    def _on_settings_saved(self, data: dict):
        for sec, items in data.items():
            for k, v in items.items():
                self.cfg.set(sec, k, v, immediate_save=True)

        self.presence.update_config(
            phone_ip=data["presence"]["phone_ip"],
            phone_bt_name=data["presence"]["phone_bt_name"],
            away_timeout=data["presence"]["away_timeout_seconds"]
        )
        self.light.update_credentials(
            ip=data["lightbar"]["ip"],
            token=data["lightbar"]["token"]
        )
        self.timer_mgr.update_config(
            pomo_mins=data["timer"]["pomodoro_minutes"],
            sed_mins=data["timer"]["sedentary_reminder_minutes"]
        )
        self.tray_icon.showMessage(
            "设置中心",
            "中控台联动与配置已保存并立即生效！",
            self.app_icon,
            2000
        )

    def _quit_app(self):
        self.session_monitor.stop()
        self.fullscreen_monitor.stop()
        self.camera_monitor.stop()
        self.bt_monitor.stop()
        self.presence.stop()
        self.timer_mgr.stop()
        self.light.close()
        QApplication.quit()


def main():
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    app.setApplicationName("工位中控台")
    app.setApplicationDisplayName("工位中控台")

    base_dir = os.path.dirname(os.path.abspath(__file__))
    ico_path = os.path.join(base_dir, "app_icon.ico")
    if os.path.exists(ico_path):
        app.setWindowIcon(QIcon(ico_path))

    console_app = LabDeskApp()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
