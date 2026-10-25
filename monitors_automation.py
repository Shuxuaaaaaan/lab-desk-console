import os
import time
import winreg
import threading
from typing import Callable, Optional

try:
    import win32gui
    import win32con
    import win32ts
    import win32api
    import win32process
    WIN32_AVAILABLE = True
except ImportError:
    WIN32_AVAILABLE = False


def get_process_name_by_pid(pid: int) -> str:
    """使用原生 Win32 API 快速获取进程名，无需安装重型 psutil 库"""
    if not WIN32_AVAILABLE or pid <= 0:
        return ""
    try:
        handle = win32api.OpenProcess(win32con.PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        exe = win32process.GetProcessImageFileName(handle)
        win32api.CloseHandle(handle)
        return os.path.basename(exe).lower()
    except Exception:
        try:
            handle = win32api.OpenProcess(win32con.PROCESS_QUERY_INFORMATION | win32con.PROCESS_VM_READ, False, pid)
            exe = win32process.GetModuleFileNameEx(handle, 0)
            win32api.CloseHandle(handle)
            return os.path.basename(exe).lower()
        except Exception:
            return ""


# 常见截图工具及系统外壳（防止截图遮罩或锁屏界面误触发全屏模式）
EXCLUDED_FULLSCREEN_PROCESSES = {
    "screenclippinghost.exe", "snippingtool.exe", "snipaste.exe",
    "pixpin.exe", "sharex.exe", "flameshot.exe", "lightshot.exe",
    "wechat.exe", "weixin.exe", "qq.exe", "dingtalk.exe", "feishu.exe", "lark.exe",
    "lockapp.exe", "logonui.exe", "shellexperiencehost.exe",
    "startmenuexperiencehost.exe", "searchhost.exe", "explorer.exe",
    "applicationframehost.exe", "taskmgr.exe", "systemsettings.exe"
}

EXCLUDED_WINDOW_CLASSES = {
    "workerw", "progman", "shell_traywnd", "shell_secondarytraywnd"
}


class WindowsSessionMonitor:
    """
    监听 Windows 锁屏/解锁/休眠/唤醒
    纯 Win32 事件驱动消息泵，零 CPU 占用
    """

    WM_WTSSESSION_CHANGE = 0x02B1
    WTS_SESSION_LOCK = 0x7
    WTS_SESSION_UNLOCK = 0x8
    WM_POWERBROADCAST = 0x0218
    PBT_APMSUSPEND = 0x0004
    PBT_APMRESUMEAUTOMATIC = 0x0012

    def __init__(self, on_lock: Callable, on_unlock: Callable):
        self.on_lock = on_lock
        self.on_unlock = on_unlock
        self._thread: Optional[threading.Thread] = None
        self._running = False
        self._hwnd = None

    def start(self):
        if not WIN32_AVAILABLE:
            return
        self._running = True
        self._thread = threading.Thread(target=self._run_msg_loop, daemon=True, name="SessionMonitorThread")
        self._thread.start()

    def _wnd_proc(self, hwnd, msg, wparam, lparam):
        if msg == self.WM_WTSSESSION_CHANGE:
            if wparam == self.WTS_SESSION_LOCK:
                self.on_lock()
            elif wparam == self.WTS_SESSION_UNLOCK:
                self.on_unlock()
        elif msg == self.WM_POWERBROADCAST:
            if wparam == self.PBT_APMSUSPEND:
                self.on_lock()
            elif wparam == self.PBT_APMRESUMEAUTOMATIC:
                self.on_unlock()
        return win32gui.DefWindowProc(hwnd, msg, wparam, lparam)

    def _run_msg_loop(self):
        wc = win32gui.WNDCLASS()
        wc.lpfnWndProc = self._wnd_proc
        wc.lpszClassName = "LabDeskConsole_SessionMonitor_Class"
        wc.hInstance = win32api.GetModuleHandle(None)

        try:
            win32gui.RegisterClass(wc)
        except Exception:
            pass

        self._hwnd = win32gui.CreateWindow(
            wc.lpszClassName,
            "LabDeskSessionMsgReceiver",
            0, 0, 0, 0, 0, 0, 0, wc.hInstance, None
        )

        try:
            win32ts.WTSRegisterSessionNotification(self._hwnd, win32ts.NOTIFY_FOR_THIS_SESSION)
        except Exception:
            pass

        win32gui.PumpMessages()

    def stop(self):
        self._running = False
        if self._hwnd and WIN32_AVAILABLE:
            try:
                win32ts.WTSUnRegisterSessionNotification(self._hwnd)
                win32gui.DestroyWindow(self._hwnd)
            except Exception:
                pass


class FullscreenMonitor:
    """
    监听前台应用是否处于全屏沉浸（游戏/观影）模式
    精准排除截图工具（Snipaste/PixPin/SnippingTool等）与锁屏界面，具备 3 秒持续防抖
    """

    def __init__(
        self,
        on_enter_fullscreen: Optional[Callable] = None,
        on_exit_fullscreen: Optional[Callable] = None,
        interval: float = 0.6
    ):
        self.on_enter_fullscreen = on_enter_fullscreen
        self.on_exit_fullscreen = on_exit_fullscreen
        self.interval = interval
        self.is_fullscreen = False
        self.is_session_locked = False
        self._running = False
        self._thread: Optional[threading.Thread] = None

        # 防抖判定：持续全屏超过 3.0 秒才进入压暗，彻底防止瞬态截图误触
        self._fullscreen_start_time: Optional[float] = None
        self._restore_start_time: Optional[float] = None
        self.MIN_FULLSCREEN_DURATION = 3.0
        self.MIN_RESTORE_DURATION = 1.2

    def set_locked(self, locked: bool):
        """系统锁屏时暂停全屏检测，防止将 LockApp 锁屏界面误判为全屏"""
        self.is_session_locked = locked
        if locked:
            self._fullscreen_start_time = None
            self._restore_start_time = None
            self.is_fullscreen = False

    def start(self):
        if not WIN32_AVAILABLE:
            return
        self._running = True
        self._thread = threading.Thread(target=self._poll_loop, daemon=True, name="FullscreenMonitorThread")
        self._thread.start()

    def stop(self):
        self._running = False

    def _check_fullscreen_raw(self) -> bool:
        if not WIN32_AVAILABLE or self.is_session_locked:
            return False

        try:
            hwnd = win32gui.GetForegroundWindow()
            if not hwnd:
                return False

            # 1. 标题检查与截图关键词过滤
            title = win32gui.GetWindowText(hwnd).strip()
            if not title:
                return False
            lower_title = title.lower()
            if any(k in lower_title for k in ["截图", "snip", "snipping", "screen capture", "picker"]):
                return False

            # 2. 排除系统外壳窗口类
            class_name = win32gui.GetClassName(hwnd).lower()
            if class_name in EXCLUDED_WINDOW_CLASSES:
                return False

            # 3. 排除工具浮层窗口 (WS_EX_TOOLWINDOW)
            ex_style = win32gui.GetWindowLong(hwnd, win32con.GWL_EXSTYLE)
            if ex_style & win32con.WS_EX_TOOLWINDOW:
                return False

            # 4. 检查进程名排除黑名单
            try:
                _, pid = win32process.GetWindowThreadProcessId(hwnd)
                if pid > 0:
                    p_name = get_process_name_by_pid(pid)
                    if p_name in EXCLUDED_FULLSCREEN_PROCESSES:
                        return False
            except Exception:
                pass

            # 5. 窗口实际几何覆盖全屏幕检测
            rect = win32gui.GetWindowRect(hwnd)
            sw = win32api.GetSystemMetrics(win32con.SM_CXSCREEN)
            sh = win32api.GetSystemMetrics(win32con.SM_CYSCREEN)

            if rect[0] <= 0 and rect[1] <= 0 and rect[2] >= sw and rect[3] >= sh:
                return True
        except Exception:
            pass
        return False

    def _poll_loop(self):
        while self._running:
            if self.is_session_locked:
                time.sleep(self.interval)
                continue

            raw_fs = self._check_fullscreen_raw()
            now = time.time()

            if raw_fs:
                self._restore_start_time = None
                if not self.is_fullscreen:
                    if self._fullscreen_start_time is None:
                        self._fullscreen_start_time = now
                    elif now - self._fullscreen_start_time >= self.MIN_FULLSCREEN_DURATION:
                        self.is_fullscreen = True
                        if self.on_enter_fullscreen:
                            self.on_enter_fullscreen()
            else:
                self._fullscreen_start_time = None
                if self.is_fullscreen:
                    if self._restore_start_time is None:
                        self._restore_start_time = now
                    elif now - self._restore_start_time >= self.MIN_RESTORE_DURATION:
                        self.is_fullscreen = False
                        if self.on_exit_fullscreen:
                            self.on_exit_fullscreen()

            time.sleep(self.interval)


class CameraMonitor:
    """
    监听 Windows 摄像头是否被应用激活（微信视频 / 腾讯会议 / 飞书 / OBS 等）
    通过注册表 ConsentStore 查询，开销微乎其微
    """

    REG_PATH = r"SOFTWARE\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\webcam"

    def __init__(self, on_camera_on: Callable, on_camera_off: Callable, interval: float = 1.5):
        self.on_camera_on = on_camera_on
        self.on_camera_off = on_camera_off
        self.interval = interval
        self.is_camera_active = False
        self._running = False
        self._thread: Optional[threading.Thread] = None

    def start(self):
        self._running = True
        self._thread = threading.Thread(target=self._poll_loop, daemon=True, name="CameraMonitorThread")
        self._thread.start()

    def stop(self):
        self._running = False

    def _check_webcam_in_use(self) -> bool:
        """检查注册表中是否有任何应用正在使用摄像头 (LastUsedTimeStop == 0)"""
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, self.REG_PATH) as root_key:
                # 1. 检查 UWP 应用
                num_subkeys, _, _ = winreg.QueryInfoKey(root_key)
                for i in range(num_subkeys):
                    subkey_name = winreg.EnumKey(root_key, i)
                    if subkey_name == "NonPackaged":
                        continue
                    try:
                        with winreg.OpenKey(root_key, subkey_name) as app_key:
                            stop_time, _ = winreg.QueryValueEx(app_key, "LastUsedTimeStop")
                            start_time, _ = winreg.QueryValueEx(app_key, "LastUsedTimeStart")
                            if stop_time == 0 and start_time > 0:
                                return True
                    except (FileNotFoundError, OSError):
                        pass

                # 2. 检查 Win32 传统应用 (微信、腾讯会议、飞书、OBS等)
                try:
                    with winreg.OpenKey(root_key, "NonPackaged") as non_packaged_key:
                        np_subkeys, _, _ = winreg.QueryInfoKey(non_packaged_key)
                        for j in range(np_subkeys):
                            np_app_name = winreg.EnumKey(non_packaged_key, j)
                            try:
                                with winreg.OpenKey(non_packaged_key, np_app_name) as app_key:
                                    stop_time, _ = winreg.QueryValueEx(app_key, "LastUsedTimeStop")
                                    start_time, _ = winreg.QueryValueEx(app_key, "LastUsedTimeStart")
                                    if stop_time == 0 and start_time > 0:
                                        return True
                            except (FileNotFoundError, OSError):
                                pass
                except FileNotFoundError:
                    pass
        except Exception:
            pass
        return False

    def _poll_loop(self):
        while self._running:
            active = self._check_webcam_in_use()
            if active != self.is_camera_active:
                self.is_camera_active = active
                if self.is_camera_active:
                    self.on_camera_on()
                else:
                    self.on_camera_off()
            time.sleep(self.interval)
