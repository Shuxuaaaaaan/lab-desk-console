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

from PyQt6.QtCore import Qt, QTimer, QRectF, QByteArray
from PyQt6.QtWidgets import QApplication, QSystemTrayIcon, QMenu
from PyQt6.QtGui import QIcon, QPainter, QAction, QPixmap
from PyQt6.QtSvg import QSvgRenderer

from config_manager import ConfigManager
from device_lightbar import Mijia1SLight
from device_lcd import DotMatrixLCDController
from timer_manager import TimerManager
from ui_console import ConsoleFlyout
from register_shortcut import register_app_shortcut
from monitors_automation import WindowsSessionMonitor, FullscreenMonitor, CameraMonitor
from telemetry_providers import AINotificationListener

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


def create_tray_icon(light_on: bool = True) -> QIcon:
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

        self.timer_mgr = TimerManager(
            focus_minutes=self.cfg.get("timer", "pomodoro_focus_minutes", 30),
            break_minutes=self.cfg.get("timer", "pomodoro_break_minutes", 10),
            sedentary_minutes=self.cfg.get("timer", "sedentary_reminder_minutes", 50)
        )

        self.lcd_auto_brightness = self.cfg.get("lcd", "auto_brightness", True)
        init_lcd_bri = self.light.brightness if self.lcd_auto_brightness else self.cfg.get("lcd", "brightness", 80)
        init_lcd_modes = self.cfg.get("lcd", "modes", None)
        if not init_lcd_modes:
            legacy_m = self.cfg.get("lcd", "mode", "clock")
            init_lcd_modes = [legacy_m] if legacy_m in ("clock", "stats", "pomo", "pet", "audio", "ai") else ["clock"]
        self.lcd = DotMatrixLCDController(
            port=self.cfg.get("lcd", "port", "AUTO"),
            power=self.cfg.get("lcd", "power", True),
            brightness=init_lcd_bri,
            modes=init_lcd_modes,
            mode_rules=self.cfg.get("lcd", "mode_rules", {}),
            state_provider=self._get_lcd_state,
        )

        # 状态备份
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

        # 同步初始状态到 UI（避免后台线程早于信号绑定时漏刷新）
        self.flyout.update_lcd_status(self.lcd.is_connected(), self.lcd.get_status_detail())
        self.flyout.update_timer_targets(
            self.timer_mgr.focus_target_minutes,
            self.timer_mgr.break_target_minutes,
            self.timer_mgr.sedentary_target_minutes,
        )
        self.flyout.update_pomodoro(
            self.timer_mgr.pomo_remaining_seconds,
            self.timer_mgr.get_pomo_string(),
            self.timer_mgr.pomo_state,
            self.timer_mgr.pomo_phase,
            self.timer_mgr.current_phase_target_seconds,
        )
        self.flyout.update_health(
            self.timer_mgr.sed_remaining_seconds,
            self.timer_mgr.get_sed_string(),
            self.timer_mgr.get_sed_display_status(),
            self.timer_mgr.sedentary_target_minutes,
        )

        # 任务栏托盘
        self.tray_icon = QSystemTrayIcon()
        self.tray_icon.setIcon(create_tray_icon(light_on=self.light.power))
        self.tray_icon.setToolTip("工位中控台 (Lab Desk Console)")
        self.tray_icon.activated.connect(self._on_tray_activated)

        self._build_tray_menu()
        self.tray_icon.show()

        # 启动后台异步监控
        self.ai_notif_listener = AINotificationListener(on_ai_alert=self._on_ai_notification)
        self.timer_mgr.start()
        self.session_monitor.start()
        self.fullscreen_monitor.start()
        self.camera_monitor.start()

        # 回收初始化内存
        gc.collect()

    def _get_lcd_state(self) -> dict:
        return {
            "light_on": self.light.power,
            "light_bri": self.light.brightness,
            "pomo_str": self.timer_mgr.get_pomo_string(),
            "pomo_state": self.timer_mgr.pomo_state,
            "pomo_phase": self.timer_mgr.pomo_phase,
            "pomo_remaining": self.timer_mgr.pomo_remaining_seconds,
            "pomo_total": self.timer_mgr.current_phase_target_seconds,
            "pomo_focus_mins": self.timer_mgr.focus_target_minutes,
            "pomo_break_mins": self.timer_mgr.break_target_minutes,
        }

    def _bind_events(self):
        # 挂灯交互
        self.flyout.light_power_changed.connect(self._on_light_power)
        self.flyout.light_brightness_changed.connect(self._on_light_brightness)
        self.flyout.light_temp_changed.connect(self._on_light_temp)
        self.flyout.light_scene_selected.connect(self._on_light_scene)

        # 点阵屏交互
        self.flyout.about_to_show.connect(self.lcd.reload_extras_if_needed)
        self.flyout.lcd_power_changed.connect(self._on_lcd_power)
        self.flyout.lcd_auto_brightness_changed.connect(self._on_lcd_auto_brightness)
        self.flyout.lcd_brightness_changed.connect(self._on_lcd_brightness)
        self.flyout.lcd_modes_changed.connect(self._on_lcd_modes)
        self.flyout.lcd_mode_rules_changed.connect(self._on_lcd_mode_rules)
        self.lcd.status_changed.connect(self.flyout.update_lcd_status)
        self.lcd.modes_changed.connect(self.flyout.update_lcd_modes)

        # 番茄钟与健康
        self.flyout.pomodoro_toggled.connect(self._on_pomo_toggled)
        self.flyout.pomodoro_reset.connect(self._on_pomo_reset)
        self.flyout.pomodoro_focus_changed.connect(self._on_pomo_focus_changed)
        self.flyout.pomodoro_break_changed.connect(self._on_pomo_break_changed)
        self.flyout.sedentary_toggled.connect(self.timer_mgr.toggle_sedentary)
        self.flyout.sedentary_reset.connect(self.timer_mgr.reset_sedentary)
        self.flyout.sedentary_changed.connect(self._on_sedentary_changed)
        self.timer_mgr.pomo_tick.connect(self._on_pomo_tick)
        self.timer_mgr.pomo_phase_finished.connect(self._notify_pomo_phase_finished)
        self.timer_mgr.health_tick.connect(self.flyout.update_health)
        self.timer_mgr.sedentary_alert.connect(self._notify_sedentary)

        # 设置保存
        self.flyout.settings_saved.connect(self._on_settings_saved)

        # 硬件状态同步
        self.light.set_state_change_callback(self._on_light_hardware_changed)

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
        self.lcd.notify_state_changed()

    def _on_light_brightness(self, bri: int):
        self.light.set_brightness(bri)
        self.cfg.set("lightbar", "current_brightness", bri)
        self._sync_lcd_auto_brightness()
        self.lcd.notify_state_changed()

    def _on_light_temp(self, temp: int):
        self.light.set_color_temp(temp)
        self.cfg.set("lightbar", "current_temp", temp)

    def _on_light_scene(self, bri: int, temp: int):
        self.light.set_scene(bri, temp)
        self.cfg.set("lightbar", "current_brightness", bri)
        self.cfg.set("lightbar", "current_temp", temp)
        self._update_tray_icon()
        self._sync_lcd_auto_brightness()
        self.lcd.notify_state_changed()

    def _on_light_hardware_changed(self, power: bool, bri: int, temp: int):
        self.cfg.set("lightbar", "is_on", power)
        self.cfg.set("lightbar", "current_brightness", bri)
        self.cfg.set("lightbar", "current_temp", temp)
        self._update_tray_icon()
        self._sync_lcd_auto_brightness()
        self.lcd.notify_state_changed()

    def _update_tray_icon(self):
        self.tray_icon.setIcon(create_tray_icon(light_on=self.light.power))
        if hasattr(self, "act_power"):
            self.act_power.setText("关灯" if self.light.power else "开灯")

    # ================= 点阵屏交互 =================

    def _sync_lcd_auto_brightness(self):
        if self.lcd_auto_brightness:
            bri = self.light.brightness
            self.lcd.set_brightness(bri)
            QTimer.singleShot(0, lambda b=bri: self.flyout.sync_lcd_brightness_display(b))

    def _on_lcd_power(self, on: bool):
        self.lcd.set_power(on)
        self.cfg.set("lcd", "power", on, immediate_save=True)

    def _on_lcd_auto_brightness(self, enabled: bool):
        self.lcd_auto_brightness = bool(enabled)
        self.cfg.set("lcd", "auto_brightness", self.lcd_auto_brightness, immediate_save=True)
        if self.lcd_auto_brightness:
            self._sync_lcd_auto_brightness()

    def _on_lcd_brightness(self, bri: int):
        self.lcd.set_brightness(bri)
        self.cfg.set("lcd", "brightness", bri)

    def _on_lcd_modes(self, modes: list[str]):
        self.lcd.set_modes(modes)
        self.cfg.set("lcd", "modes", modes, immediate_save=True)

    def _on_lcd_mode_rules(self, rules: dict):
        self.lcd.set_mode_rules(rules)
        self.cfg.set("lcd", "mode_rules", self.lcd.get_mode_rules(), immediate_save=True)

    def _on_ai_notification(self, payload):
        if isinstance(payload, dict):
            self.lcd.trigger_alert(
                "ai",
                payload.get("message") or "AI AGENT ALERT",
                10.0,
                ai_provider=payload.get("provider", ""),
                ai_state=payload.get("state", ""),
                ai_brand=payload.get("brand", ""),
            )
        else:
            self.lcd.trigger_alert("ai", str(payload or "AGENT NEED INPUT!"), 10.0)

    # ================= 智能自动化联动 (静默优雅，杜绝通知轰炸) =================

    def _on_screen_lock(self):
        """Win+L 锁屏或系统休眠"""
        self.fullscreen_monitor.set_locked(True)
        self.lcd.on_session_lock()
        if self.cfg.get("automation", "screen_lock_sync", True):
            self.was_on_before_lock = self.light.power
            self.brightness_before_lock = self.light.brightness
            if self.light.power:
                self.light.set_power(False)
                self._update_tray_icon()

    def _on_screen_unlock(self):
        """系统解锁或睡眠唤醒"""
        self.fullscreen_monitor.set_locked(False)
        self.lcd.on_session_unlock()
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
        self._sync_lcd_auto_brightness()

    def _on_fullscreen_exit(self):
        """退出全屏状态（静默恢复，不弹通知）"""
        if self.cfg.get("automation", "fullscreen_game_sync", True) and hasattr(self, "pre_game_brightness") and self.pre_game_brightness is not None:
            if self.light.power:
                self.light.set_brightness(self.pre_game_brightness)
                self._sync_lcd_auto_brightness()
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
            self._sync_lcd_auto_brightness()

    def _on_camera_deactivated(self):
        """摄像头关闭（静默恢复）"""
        if self.cfg.get("automation", "camera_sync", True) and hasattr(self, "pre_camera_brightness") and self.pre_camera_brightness is not None:
            if not getattr(self, "pre_camera_was_on", True):
                self.light.set_power(False)
            else:
                self.light.set_brightness(self.pre_camera_brightness)
            self.pre_camera_brightness = None
            self._update_tray_icon()
            self._sync_lcd_auto_brightness()

    # ================= 番茄钟与健康关怀 =================

    def _on_pomo_toggled(self):
        self.timer_mgr.toggle_pomodoro()
        self.lcd.notify_state_changed()

    def _on_pomo_reset(self):
        self.timer_mgr.reset_pomodoro()
        self.lcd.notify_state_changed()

    def _on_pomo_focus_changed(self, mins: int):
        new_mins = self.timer_mgr.set_focus_minutes(mins)
        self.cfg.set("timer", "pomodoro_focus_minutes", new_mins, immediate_save=True)
        self.flyout.update_timer_targets(
            self.timer_mgr.focus_target_minutes,
            self.timer_mgr.break_target_minutes,
            self.timer_mgr.sedentary_target_minutes,
        )
        self.lcd.notify_state_changed()

    def _on_pomo_break_changed(self, mins: int):
        new_mins = self.timer_mgr.set_break_minutes(mins)
        self.cfg.set("timer", "pomodoro_break_minutes", new_mins, immediate_save=True)
        self.flyout.update_timer_targets(
            self.timer_mgr.focus_target_minutes,
            self.timer_mgr.break_target_minutes,
            self.timer_mgr.sedentary_target_minutes,
        )
        self.lcd.notify_state_changed()

    def _on_sedentary_changed(self, mins: int):
        new_mins = self.timer_mgr.set_sedentary_minutes(mins)
        self.cfg.set("timer", "sedentary_reminder_minutes", new_mins, immediate_save=True)
        self.flyout.update_timer_targets(
            self.timer_mgr.focus_target_minutes,
            self.timer_mgr.break_target_minutes,
            self.timer_mgr.sedentary_target_minutes,
        )

    def _on_pomo_tick(self, remaining_sec: int, time_str: str, state: str, phase: str, target_sec: int):
        self.flyout.update_pomodoro(remaining_sec, time_str, state, phase, target_sec)

    def _notify_pomo_phase_finished(self, finished_phase: str):
        if finished_phase == "focus":
            self.lcd.trigger_alert("timer", "BREAK! REST NOW", 10.0, ai_state="break", ai_brand="POMODORO")
            self.tray_icon.showMessage(
                "本轮学习结束！",
                f"已自动进入 {self.timer_mgr.break_target_minutes} 分钟休息阶段，放松活动一下吧。",
                self.app_icon,
                5000
            )
        else:
            self.lcd.trigger_alert("timer", "FOCUS! WORK NOW", 10.0, ai_state="focus", ai_brand="POMODORO")
            self.tray_icon.showMessage(
                "休息结束！",
                f"已自动开始新一轮 {self.timer_mgr.focus_target_minutes} 分钟学习专注。",
                self.app_icon,
                5000
            )
        self.lcd.notify_state_changed()

    def _notify_sedentary(self):
        target = self.timer_mgr.sedentary_target_minutes
        self.lcd.trigger_alert("timer", "TIME UP! MOVE NOW", 10.0, ai_state="sedentary", ai_brand="HEALTH")
        self.tray_icon.showMessage(
            "久坐关怀提醒",
            f"你已连续在工位专注工作 {target} 分钟，喝口水、放松一下双眼吧！",
            self.app_icon,
            4000
        )

    def _on_settings_saved(self, data: dict):
        for sec, items in data.items():
            for k, v in items.items():
                self.cfg.set(sec, k, v, immediate_save=True)

        self.light.update_credentials(
            ip=data["lightbar"]["ip"],
            token=data["lightbar"]["token"]
        )
        self.lcd.set_port(data["lcd"]["port"])
        self.timer_mgr.update_config(
            focus_mins=data["timer"]["pomodoro_focus_minutes"],
            break_mins=data["timer"]["pomodoro_break_minutes"],
            sed_mins=data["timer"]["sedentary_reminder_minutes"]
        )
        self.flyout.update_timer_targets(
            self.timer_mgr.focus_target_minutes,
            self.timer_mgr.break_target_minutes,
            self.timer_mgr.sedentary_target_minutes,
        )
        self.lcd.notify_state_changed()
        self.tray_icon.showMessage(
            "设置中心",
            "中控台联动与配置已保存并立即生效！",
            self.app_icon,
            2000
        )

    def _quit_app(self):
        self.ai_notif_listener.stop()
        self.session_monitor.stop()
        self.fullscreen_monitor.stop()
        self.camera_monitor.stop()
        self.lcd.stop()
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
