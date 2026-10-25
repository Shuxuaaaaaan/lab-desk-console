import os
import sys
import winreg
from PyQt6.QtCore import Qt, QTimer, QPoint
from PyQt6.QtWidgets import QApplication, QSystemTrayIcon, QMenu, QMessageBox
from PyQt6.QtGui import QIcon, QPainter, QColor, QPen, QAction, QPixmap

from config_manager import ConfigManager
from device_lightbar import Mijia1SLight
from monitor_bluetooth import BluetoothBatteryMonitor
from monitor_server import ServerMonitor
from presence_detector import PresenceDetector
from timer_manager import TimerManager
from ui_console import ConsoleFlyout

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
                script_path = os.path.abspath(__file__)
                python_exe = sys.executable
                pythonw_exe = python_exe.replace("python.exe", "pythonw.exe")
                cmd = f'"{pythonw_exe}" "{script_path}"'
                winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, cmd)
            else:
                try:
                    winreg.DeleteValue(key, APP_NAME)
                except FileNotFoundError:
                    pass
    except Exception as e:
        print(f"[Autostart] 设置开机自启失败: {e}")


def create_tray_icon(is_present: bool = True, light_on: bool = True) -> QIcon:
    """动态生成具有工位在线/挂灯状态的精致托盘图标 (32x32)"""
    pixmap = QPixmap(32, 32)
    pixmap.fill(Qt.GlobalColor.transparent)

    p = QPainter(pixmap)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)

    # 挂灯横杆 (Lamp Bar)
    bar_color = QColor("#f59e0b") if light_on else QColor("#64748b")
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(bar_color)
    p.drawRoundedRect(4, 7, 24, 4, 2, 2)

    # 支架与底座
    p.setBrush(QColor("#94a3b8"))
    p.drawRect(15, 11, 2, 10)
    p.drawRoundedRect(10, 21, 12, 3, 1, 1)

    # 发光光束示意 (开灯时)
    if light_on:
        p.setPen(QPen(QColor(245, 158, 11, 80), 1))
        p.drawLine(7, 12, 3, 19)
        p.drawLine(25, 12, 29, 19)

    # 右下角手机在场绿点 / 离座灰点
    dot_color = QColor("#10b981") if is_present else QColor("#475569")
    p.setBrush(dot_color)
    p.setPen(QPen(QColor("#0f172a"), 1.5))
    p.drawEllipse(21, 21, 9, 9)

    p.end()
    return QIcon(pixmap)


class LabDeskApp:
    def __init__(self):
        # 1. 配置中心
        base_dir = os.path.dirname(os.path.abspath(__file__))
        config_path = os.path.join(base_dir, "config.json")
        self.cfg = ConfigManager(config_path)

        # 2. 核心硬件与监测服务
        self.light = Mijia1SLight(
            ip=self.cfg.get("lightbar", "ip", ""),
            token=self.cfg.get("lightbar", "token", ""),
            initial_on=self.cfg.get("lightbar", "is_on", True),
            initial_bri=self.cfg.get("lightbar", "current_brightness", 85),
            initial_temp=self.cfg.get("lightbar", "current_temp", 5000)
        )

        self.bt_monitor = BluetoothBatteryMonitor(
            check_interval_seconds=self.cfg.get("bluetooth", "check_interval_seconds", 30)
        )

        self.server_monitor = ServerMonitor(
            host=self.cfg.get("server", "host", "192.168.31.100"),
            port=self.cfg.get("server", "port", 22),
            username=self.cfg.get("server", "username", "shuxuan"),
            key_path=self.cfg.get("server", "key_path", ""),
            check_interval_seconds=self.cfg.get("server", "check_interval_seconds", 10)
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

        # 3. 悬浮中控台 UI
        self.flyout = ConsoleFlyout(self.cfg)
        self._bind_events()

        # 4. 系统任务栏托盘
        self.tray_icon = QSystemTrayIcon()
        self.tray_icon.setIcon(create_tray_icon(is_present=True, light_on=self.light.power))
        self.tray_icon.setToolTip("实验室桌面控制台 (Lab Desk Console)")
        self.tray_icon.activated.connect(self._on_tray_activated)

        self._build_tray_menu()
        self.tray_icon.show()

        # 5. 启动各个异步监测子线程
        self.bt_monitor.start()
        self.server_monitor.start()
        self.presence.start()
        self.timer_mgr.start()

        # 初次电量及服务器拉取
        QTimer.singleShot(500, self._initial_sync)

    def _bind_events(self):
        # 挂灯控制联动
        self.flyout.light_power_changed.connect(self._on_light_power)
        self.flyout.light_brightness_changed.connect(self._on_light_brightness)
        self.flyout.light_temp_changed.connect(self._on_light_temp)
        self.flyout.light_scene_selected.connect(self._on_light_scene)

        # 番茄钟与健康
        self.flyout.pomodoro_toggled.connect(self._on_pomodoro_toggled)
        self.flyout.water_drunk.connect(self._on_water_drunk)

        # 设置保存
        self.flyout.settings_saved.connect(self._on_settings_saved)

        # 挂灯底层状态同步
        self.light.set_state_change_callback(self._on_light_hardware_changed)

        # 外设电量回调
        self.bt_monitor.set_callback(lambda devs: QTimer.singleShot(0, lambda: self.flyout.update_bluetooth_devices(devs)))

        # 服务器性能回调
        self.server_monitor.set_callback(lambda data: QTimer.singleShot(0, lambda: self.flyout.update_server_metrics(data)))

        # 在场感知联动
        self.presence.set_callback(self._on_presence_changed)

        # 番茄钟 & 久坐回调
        self.timer_mgr.set_callbacks(
            on_pomo_tick=lambda sec, s: QTimer.singleShot(0, lambda: self.flyout.update_pomodoro(sec, s, self.timer_mgr.pomo_is_running)),
            on_pomo_finish=lambda: QTimer.singleShot(0, self._notify_pomo_finished),
            on_health_tick=lambda a, t: QTimer.singleShot(0, lambda: self.flyout.update_health(a, t)),
            on_sedentary_alert=lambda: QTimer.singleShot(0, self._notify_sedentary)
        )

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
        act_show.triggered.connect(self._show_flyout)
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

    def _initial_sync(self):
        # 初始外设与服务器状态拉取
        devs = self.bt_monitor.query_once()
        self.flyout.update_bluetooth_devices(devs)
        metrics = self.server_monitor.query_once()
        self.flyout.update_server_metrics(metrics)

    def _on_tray_activated(self, reason):
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            # 单击托盘切换悬浮窗
            if self.flyout.isVisible():
                self.flyout.hide()
            else:
                self._show_flyout()

    def _show_flyout(self):
        tray_geom = self.tray_icon.geometry()
        self.flyout.position_near_tray(tray_geom)
        self.flyout.show()
        self.flyout.activateWindow()

    def _on_light_power(self, on: bool):
        self.light.set_power(on)
        self.cfg.set("lightbar", "is_on", on)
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

    def _on_presence_changed(self, is_present: bool):
        # 切换中控台顶部指示灯
        QTimer.singleShot(0, lambda: self.flyout.update_presence(is_present))
        self.timer_mgr.set_presence(is_present)
        self._update_tray_icon()

        auto_off = self.cfg.get("presence", "auto_turn_off_light", True)
        if not is_present and auto_off:
            if self.light.power:
                self.light.set_power(False)
                self.tray_icon.showMessage(
                    "工位状态感知",
                    "检测到手机已离座，屏幕挂灯已自动熄灭。",
                    QSystemTrayIcon.MessageIcon.Information,
                    2500
                )
        elif is_present and auto_off:
            if not self.light.power:
                self.light.set_power(True)

    def _on_pomodoro_toggled(self):
        is_running = self.timer_mgr.toggle_pomodoro()
        rem_sec = self.timer_mgr.pomo_remaining_seconds
        s = self.timer_mgr.get_pomo_string()
        self.flyout.update_pomodoro(rem_sec, s, is_running)

    def _on_water_drunk(self):
        self.timer_mgr.drink_water()
        self.tray_icon.showMessage(
            "健康打卡",
            "已记录喝水！久坐专注时长已重置。",
            QSystemTrayIcon.MessageIcon.Information,
            2000
        )

    def _notify_pomo_finished(self):
        self.tray_icon.showMessage(
            "🍅 番茄钟完成！",
            "一个番茄时钟已结束，建议起立活动放松 5 分钟。",
            QSystemTrayIcon.MessageIcon.Information,
            4000
        )

    def _notify_sedentary(self):
        self.tray_icon.showMessage(
            "🍵 久坐关怀提醒",
            "你已连续在工位专注工作 50 分钟，喝口水、放松一下双眼吧！",
            QSystemTrayIcon.MessageIcon.Warning,
            4000
        )

    def _on_settings_saved(self, data: dict):
        for sec, items in data.items():
            for k, v in items.items():
                self.cfg.set(sec, k, v)

        # 实时生效至各后台监测器
        self.presence.update_config(
            phone_ip=data["presence"]["phone_ip"],
            phone_bt_name=data["presence"]["phone_bt_name"],
            away_timeout=data["presence"]["away_timeout_seconds"]
        )
        self.server_monitor.update_config(
            host=data["server"]["host"],
            port=data["server"]["port"],
            username=data["server"]["username"],
            key_path=data["server"]["key_path"]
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
            "中控台配置已保存并立即生效！",
            QSystemTrayIcon.MessageIcon.Information,
            2000
        )

    def _quit_app(self):
        self.bt_monitor.stop()
        self.server_monitor.stop()
        self.presence.stop()
        self.timer_mgr.stop()
        self.light.close()
        QApplication.quit()


def main():
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)

    console_app = LabDeskApp()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
