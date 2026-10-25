import os
import sys
import gc
import ctypes
import winreg

# 1. 显式设置 Windows 原生 AppUserModelID，使系统通知识别为「工位中控台」
APP_ID = "Shuxuan.LabDeskConsole.App"
try:
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
except Exception:
    pass

from PyQt6.QtCore import Qt, QTimer, QPointF, QRectF, QByteArray
from PyQt6.QtWidgets import QApplication, QSystemTrayIcon, QMenu
from PyQt6.QtGui import QIcon, QPainter, QAction, QPixmap
from PyQt6.QtSvg import QSvgRenderer

from config_manager import ConfigManager
from device_lightbar import Mijia1SLight
from monitor_bluetooth import BluetoothBatteryMonitor
from presence_detector import PresenceDetector
from timer_manager import TimerManager
from ui_console import ConsoleFlyout
from ui_countdown import PresenceCountdownPill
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


# ================= 官方 Google Material Symbols 浅色单色线条矢量托盘图标 =================
# 采用标准 24x24 Material Symbols Lightbulb Outline，完美契合 Windows 11/10 原生任务栏
SVG_GOOGLE_LIGHT_ON = """<svg xmlns="http://www.w3.org/2000/svg" height="24" width="24" viewBox="0 0 24 24">
  <path fill="#f8fafc" d="M9 21c0 .55.45 1 1 1h4c.55 0 1-.45 1-1v-1H9v1zm3-19C8.14 2 5 5.14 5 9c0 2.38 1.19 4.47 3 5.74V17c0 .55.45 1 1 1h6c.55 0 1-.45 1-1v-2.26c1.81-1.27 3-3.36 3-5.74 0-3.86-3.14-7-7-7zm2.85 11.1l-.85.6V16h-4v-2.3l-.85-.6C7.8 12.16 7 10.63 7 9c0-2.76 2.24-5 5-5s5 2.24 5 5c0 1.63-.8 3.16-2.15 4.1z"/>
</svg>"""

SVG_GOOGLE_LIGHT_OFF = """<svg xmlns="http://www.w3.org/2000/svg" height="24" width="24" viewBox="0 0 24 24">
  <path fill="#64748b" d="M9 21c0 .55.45 1 1 1h4c.55 0 1-.45 1-1v-1H9v1zm3-19C8.14 2 5 5.14 5 9c0 2.38 1.19 4.47 3 5.74V17c0 .55.45 1 1 1h6c.55 0 1-.45 1-1v-2.26c1.81-1.27 3-3.36 3-5.74 0-3.86-3.14-7-7-7zm2.85 11.1l-.85.6V16h-4v-2.3l-.85-.6C7.8 12.16 7 10.63 7 9c0-2.76 2.24-5 5-5s5 2.24 5 5c0 1.63-.8 3.16-2.15 4.1z"/>
</svg>"""


def create_tray_icon(is_present: bool = True, light_on: bool = True) -> QIcon:
    """使用 Google Material Symbols 官方单色线条图标渲染托盘图标，开灯为亮白，关灯为静默深灰"""
    size = 64
    svg_str = SVG_GOOGLE_LIGHT_ON if light_on else SVG_GOOGLE_LIGHT_OFF
    renderer = QSvgRenderer(QByteArray(svg_str.encode("utf-8")))
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    p = QPainter(pixmap)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    renderer.render(p, QRectF(4, 4, size - 8, size - 8))
    p.end()
    return QIcon(pixmap)


class LabDeskApp:
    def __init__(self):
        base_dir = os.path.dirname(os.path.abspath(__file__))
        config_path = os.path.join(base_dir, "config.json")
        self.cfg = ConfigManager(config_path)

        register_app_shortcut()

        # 加载定制高清应用图标 (用于通知消息卡片、窗口图标)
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

        # 状态备份
        self.was_on_before_lock = self.light.power
        self.brightness_before_lock = self.light.brightness
        self.pre_game_brightness = None
        self.pre_camera_was_on = False
        self.pre_camera_brightness = None

        # 离网确认倒计时状态与弹窗组件
        self.is_countdown_active = False
        self.countdown_pill = PresenceCountdownPill()
        self.countdown_pill.confirmed.connect(self._on_presence_confirmed)
        self.countdown_pill.timeout.connect(self._on_presence_countdown_timeout)
        self.countdown_pill.lock_now.connect(self._on_presence_lock_now)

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
        self.tray_icon.messageClicked.connect(self._on_tray_message_clicked)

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

    # ================= 智能自动化联动 (静默优雅，杜绝通知轰炸) =================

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
        """全屏游戏或观影沉浸模式（静默调光，不弹通知）"""
        if self.fullscreen_monitor.is_session_locked:
            return
        if not self.cfg.get("automation", "fullscreen_game_sync", True):
            return
        if self.camera_monitor.is_camera_active:
            return
        if not self.light.power:
            return

        self.pre_game_brightness = self.light.brightness
        dim_val = self.cfg.get("automation", "fullscreen_dim_brightness", 25)
        self.light.set_brightness(dim_val)

    def _on_fullscreen_exit(self):
        """退出全屏状态（静默恢复，不弹通知）"""
        if self.cfg.get("automation", "fullscreen_game_sync", True) and hasattr(self, "pre_game_brightness") and self.pre_game_brightness is not None:
            if self.light.power:
                self.light.set_brightness(self.pre_game_brightness)
            self.pre_game_brightness = None

    def _on_camera_activated(self):
        """检测到摄像头开启（视频会议/通话，静默切换补光）"""
        if self.cfg.get("automation", "camera_sync", True):
            self.pre_camera_was_on = self.light.power
            self.pre_camera_brightness = self.light.brightness
            fill_val = self.cfg.get("automation", "camera_fill_brightness", 100)
            if not self.light.power:
                self.light.set_power(True)
            self.light.set_brightness(fill_val)
            self._update_tray_icon()

    def _on_camera_deactivated(self):
        """摄像头关闭（静默恢复）"""
        if self.cfg.get("automation", "camera_sync", True) and hasattr(self, "pre_camera_brightness") and self.pre_camera_brightness is not None:
            if not getattr(self, "pre_camera_was_on", True):
                self.light.set_power(False)
            else:
                self.light.set_brightness(self.pre_camera_brightness)
            self.pre_camera_brightness = None
            self._update_tray_icon()

    # ================= 手机离线倒计时确认与离座锁屏关灯 =================

    def _on_presence_changed(self, is_present: bool):
        QTimer.singleShot(0, lambda: self.flyout.update_presence(is_present))
        self.timer_mgr.set_presence(is_present)
        self._update_tray_icon()

        if is_present:
            # 手机重新在网，若正处于倒计时中则立即取消
            if self.is_countdown_active:
                self.countdown_pill.dismiss()
                self.is_countdown_active = False
        else:
            # 手机不在局域网内，检查是否处于用户手动确认的免打扰期
            if self.presence.is_snoozing():
                return
            if not self.is_countdown_active:
                self.is_countdown_active = True
                cd_sec = self.cfg.get("presence", "countdown_seconds", 30)
                # 弹出底部悬浮交互胶囊条
                self.countdown_pill.start_countdown(cd_sec)
                # 发送 Windows 交互式 Toast 气泡
                self.tray_icon.showMessage(
                    "工位在座确认",
                    f"未检测到手机在局域网内。如果你仍在电脑前，请点击此处保持亮灯 ({cd_sec}秒后将自动锁屏关灯)。",
                    self.app_icon,
                    cd_sec * 1000
                )

    def _on_presence_confirmed(self):
        """用户点击确认在工位：免打扰半小时或一小时后再检测"""
        self.is_countdown_active = False
        snooze_min = self.cfg.get("presence", "snooze_duration_minutes", 30)
        self.presence.snooze(snooze_min)
        self.flyout.update_presence(True)
        self.tray_icon.showMessage(
            "工位状态保持",
            f"已确认在座，将在 {snooze_min} 分钟后再次检测手机在网状态。",
            self.app_icon,
            3000
        )

    def _on_presence_countdown_timeout(self):
        """倒计时结束用户未点击：认定用户已离席，自动锁屏并关灯"""
        self.is_countdown_active = False
        auto_lock = self.cfg.get("presence", "auto_lock_and_turn_off", True)
        if auto_lock:
            # 1. 自动执行 Windows 锁屏 (Win+L)
            try:
                ctypes.windll.user32.LockWorkStation()
            except Exception:
                pass

            # 2. 熄灭屏幕挂灯
            if self.light.power:
                self.light.set_power(False)

            self.flyout.update_presence(False)
            self._update_tray_icon()

    def _on_presence_lock_now(self):
        """用户主动点击倒计时条上的「锁屏关灯」"""
        self.countdown_pill.dismiss()
        self._on_presence_countdown_timeout()

    def _on_tray_message_clicked(self):
        """点击 Windows Toast 气泡：如果当前处于倒计时，直接响应确认"""
        if self.is_countdown_active:
            self.countdown_pill.dismiss()
            self._on_presence_confirmed()

    def _on_water_drunk(self):
        self.timer_mgr.drink_water()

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
        self.countdown_pill.dismiss()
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
