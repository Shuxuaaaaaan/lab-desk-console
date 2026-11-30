import asyncio
import ctypes
import json
import math
import os
import re
import shutil
import struct
import subprocess
import sys
import threading
import time
from datetime import datetime
from typing import Callable, Optional

import numpy as np
import requests

try:
    import pyaudiowpatch as pyaudio
    PYAUDIO_AVAILABLE = True
except Exception:
    PYAUDIO_AVAILABLE = False

try:
    from winrt.windows.media.control import (
        GlobalSystemMediaTransportControlsSessionManager as _SMTCManager,
        GlobalSystemMediaTransportControlsSessionPlaybackStatus as _SMTCStatus,
    )
    SMTC_AVAILABLE = True
except Exception:
    SMTC_AVAILABLE = False

try:
    from winrt.windows.ui.notifications import NotificationKinds as _NotifKinds
    from winrt.windows.ui.notifications.management import (
        UserNotificationListener as _NotifListener,
        UserNotificationListenerAccessStatus as _NotifAccessStatus,
    )
    NOTIF_LISTENER_AVAILABLE = True
except Exception:
    NOTIF_LISTENER_AVAILABLE = False


# ==============================================================================
# 1. Hardware Telemetry Provider (TrafficMonitor Shared Memory + Win32/NVML Fallback)
# ==============================================================================

_SHM_NAME = "Local\\LabDeskTrafficStats"
_SHM_MAGIC = 0x4C445354
_SHM_FMT = "<IIQQiiiiiiiiiff"
_SHM_SIZE = struct.calcsize(_SHM_FMT)  # 68 bytes


class _FILETIME(ctypes.Structure):
    _fields_ = [("dwLowDateTime", ctypes.c_uint32), ("dwHighDateTime", ctypes.c_uint32)]


class _MEMORYSTATUSEX(ctypes.Structure):
    _fields_ = [
        ("dwLength", ctypes.c_uint32),
        ("dwMemoryLoad", ctypes.c_uint32),
        ("ullTotalPhys", ctypes.c_uint64),
        ("ullAvailPhys", ctypes.c_uint64),
        ("ullTotalPageFile", ctypes.c_uint64),
        ("ullAvailPageFile", ctypes.c_uint64),
        ("ullTotalVirtual", ctypes.c_uint64),
        ("ullAvailVirtual", ctypes.c_uint64),
        ("ullAvailExtendedVirtual", ctypes.c_uint64),
    ]


class _MIB_IF_ROW2(ctypes.Structure):
    _fields_ = [
        ("InterfaceLuid", ctypes.c_uint64),
        ("InterfaceIndex", ctypes.c_uint32),
        ("InterfaceGuid", ctypes.c_byte * 16),
        ("Alias", ctypes.c_wchar * 257),
        ("Description", ctypes.c_wchar * 257),
        ("PhysicalAddressLength", ctypes.c_uint32),
        ("PhysicalAddress", ctypes.c_ubyte * 32),
        ("PermanentPhysicalAddress", ctypes.c_ubyte * 32),
        ("Mtu", ctypes.c_uint32),
        ("Type", ctypes.c_uint32),
        ("TunnelType", ctypes.c_uint32),
        ("MediaType", ctypes.c_uint32),
        ("PhysicalMediumType", ctypes.c_uint32),
        ("AccessType", ctypes.c_uint32),
        ("DirectionType", ctypes.c_uint32),
        ("InterfaceAndOperStatusFlags", ctypes.c_ubyte),
        ("OperStatus", ctypes.c_uint32),
        ("AdminStatus", ctypes.c_uint32),
        ("MediaConnectState", ctypes.c_uint32),
        ("NetworkGuid", ctypes.c_byte * 16),
        ("ConnectionType", ctypes.c_uint32),
        ("TransmitLinkSpeed", ctypes.c_uint64),
        ("ReceiveLinkSpeed", ctypes.c_uint64),
        ("InOctets", ctypes.c_uint64),
        ("InUcastPkts", ctypes.c_uint64),
        ("InNUcastPkts", ctypes.c_uint64),
        ("InDiscards", ctypes.c_uint64),
        ("InErrors", ctypes.c_uint64),
        ("InUnknownProtos", ctypes.c_uint64),
        ("InUcastOctets", ctypes.c_uint64),
        ("InMulticastOctets", ctypes.c_uint64),
        ("InBroadcastOctets", ctypes.c_uint64),
        ("OutOctets", ctypes.c_uint64),
        ("OutUcastPkts", ctypes.c_uint64),
        ("OutNUcastPkts", ctypes.c_uint64),
        ("OutDiscards", ctypes.c_uint64),
        ("OutErrors", ctypes.c_uint64),
        ("OutUcastOctets", ctypes.c_uint64),
        ("OutMulticastOctets", ctypes.c_uint64),
        ("OutBroadcastOctets", ctypes.c_uint64),
        ("OutQLen", ctypes.c_uint64),
    ]


class _NVMLUtil(ctypes.Structure):
    _fields_ = [("gpu", ctypes.c_uint), ("memory", ctypes.c_uint)]


class HardwareTelemetryProvider:
    """
    优先从 TrafficMonitor 插件共享内存 (Local\\LabDeskTrafficStats) 读取
    CPU/GPU 占用、温度、功耗、RAM/ROM、上传/下载速率；
    未检测到插件共享内存时无缝降级为 Win32 API + nvml.dll + GetIfTable2 原生零进程采集。
    """

    def __init__(self):
        self._lock = threading.Lock()
        self._prev_cpu_times = None
        self._prev_net = None  # (mono_ts, total_in, total_out)

        # Kernel32 SHM handle functions
        self._k32 = ctypes.windll.kernel32
        self._k32.OpenFileMappingW.restype = ctypes.c_void_p
        self._k32.OpenFileMappingW.argtypes = [ctypes.c_uint32, ctypes.c_bool, ctypes.c_wchar_p]
        self._k32.MapViewOfFile.restype = ctypes.c_void_p
        self._k32.MapViewOfFile.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_size_t]
        self._k32.UnmapViewOfFile.argtypes = [ctypes.c_void_p]
        self._k32.CloseHandle.argtypes = [ctypes.c_void_p]

        # iphlpapi GetIfTable2
        try:
            self._iphlp = ctypes.WinDLL("iphlpapi.dll")
            self._iphlp.GetIfTable2.argtypes = [ctypes.POINTER(ctypes.c_void_p)]
            self._iphlp.FreeMibTable.argtypes = [ctypes.c_void_p]
        except Exception:
            self._iphlp = None

        # NVML GPU
        self._nvml = None
        self._nvml_handle = None
        self._init_nvml()

    def _init_nvml(self):
        try:
            nvml = ctypes.WinDLL(r"C:\Windows\System32\nvml.dll")
            if nvml.nvmlInit_v2() == 0:
                h = ctypes.c_void_p()
                if nvml.nvmlDeviceGetHandleByIndex_v2(0, ctypes.byref(h)) == 0:
                    self._nvml = nvml
                    self._nvml_handle = h
                else:
                    nvml.nvmlShutdown()
        except Exception:
            self._nvml = None
            self._nvml_handle = None

    def close(self):
        if self._nvml is not None:
            try:
                self._nvml.nvmlShutdown()
            except Exception:
                pass
            self._nvml = None
            self._nvml_handle = None

    def _read_traffic_monitor_shm(self) -> Optional[dict]:
        FILE_MAP_READ = 0x0004
        h_map = self._k32.OpenFileMappingW(FILE_MAP_READ, False, _SHM_NAME)
        if not h_map:
            return None
        view = None
        try:
            view = self._k32.MapViewOfFile(h_map, FILE_MAP_READ, 0, 0, _SHM_SIZE)
            if not view:
                return None
            raw = ctypes.string_at(view, _SHM_SIZE)
            vals = struct.unpack(_SHM_FMT, raw)
            magic, ver, ts_ms, up_bps, down_bps, cpu_u, mem_u, gpu_u, hdd_u, cpu_t, gpu_t, hdd_t, mb_t, cpu_mhz, cpu_w, gpu_w = vals
            if magic != _SHM_MAGIC or ver != 1:
                return None
            now_ms = self._k32.GetTickCount64()
            if ts_ms == 0 or (now_ms >= ts_ms and now_ms - ts_ms > 5000):
                return None
            return {
                "up_bps": float(up_bps),
                "down_bps": float(down_bps),
                "cpu_pct": float(cpu_u),
                "ram_pct": float(mem_u),
                "gpu_pct": float(gpu_u),
                "hdd_pct": float(hdd_u),
                "cpu_temp": None if cpu_t < 0 else int(cpu_t),
                "gpu_temp": None if gpu_t < 0 else int(gpu_t),
                "cpu_power": None if cpu_w < 0 or math.isnan(cpu_w) else float(cpu_w),
                "gpu_power": None if gpu_w < 0 or math.isnan(gpu_w) else float(gpu_w),
            }
        except Exception:
            return None
        finally:
            if view:
                self._k32.UnmapViewOfFile(view)
            self._k32.CloseHandle(h_map)

    @staticmethod
    def _ft_int(ft: _FILETIME) -> int:
        return (ft.dwHighDateTime << 32) | ft.dwLowDateTime

    def _native_cpu_percent(self) -> float:
        try:
            idle, kernel, user = _FILETIME(), _FILETIME(), _FILETIME()
            if not self._k32.GetSystemTimes(ctypes.byref(idle), ctypes.byref(kernel), ctypes.byref(user)):
                return 0.0
            cur = (self._ft_int(idle), self._ft_int(kernel), self._ft_int(user))
            if self._prev_cpu_times is None:
                self._prev_cpu_times = cur
                return 0.0
            di = cur[0] - self._prev_cpu_times[0]
            dk = cur[1] - self._prev_cpu_times[1]
            du = cur[2] - self._prev_cpu_times[2]
            self._prev_cpu_times = cur
            tot = dk + du
            if tot <= 0:
                return 0.0
            return min(100.0, max(0.0, (tot - di) * 100.0 / tot))
        except Exception:
            return 0.0

    def _native_ram_percent(self) -> float:
        try:
            mem = _MEMORYSTATUSEX()
            mem.dwLength = ctypes.sizeof(_MEMORYSTATUSEX)
            if self._k32.GlobalMemoryStatusEx(ctypes.byref(mem)):
                return float(mem.dwMemoryLoad)
        except Exception:
            pass
        return 0.0

    @staticmethod
    def _native_rom_percent() -> float:
        try:
            u = shutil.disk_usage("C:\\")
            if u.total > 0:
                return u.used * 100.0 / u.total
        except Exception:
            pass
        return 0.0

    def _native_nvml_gpu(self) -> tuple[Optional[float], Optional[int], Optional[float]]:
        if not self._nvml or not self._nvml_handle:
            return None, None, None
        try:
            u = _NVMLUtil()
            temp = ctypes.c_uint()
            pwr = ctypes.c_uint()
            pct = float(u.gpu) if self._nvml.nvmlDeviceGetUtilizationRates(self._nvml_handle, ctypes.byref(u)) == 0 else None
            t_val = int(temp.value) if self._nvml.nvmlDeviceGetTemperature(self._nvml_handle, 0, ctypes.byref(temp)) == 0 else None
            w_val = (pwr.value / 1000.0) if self._nvml.nvmlDeviceGetPowerUsage(self._nvml_handle, ctypes.byref(pwr)) == 0 else None
            return pct, t_val, w_val
        except Exception:
            return None, None, None

    def _native_net_bps(self) -> tuple[float, float]:
        """返回 (down_bps, up_bps)，对物理网卡去重避免过滤驱动重复计数。"""
        if not self._iphlp:
            return 0.0, 0.0
        tbl_ptr = ctypes.c_void_p()
        try:
            if self._iphlp.GetIfTable2(ctypes.byref(tbl_ptr)) != 0 or not tbl_ptr:
                return 0.0, 0.0
            num = ctypes.c_uint32.from_address(tbl_ptr.value).value
            base = tbl_ptr.value + 8
            row_sz = ctypes.sizeof(_MIB_IF_ROW2)
            seen = set()
            total_in = 0
            total_out = 0
            for i in range(num):
                r = _MIB_IF_ROW2.from_address(base + i * row_sz)
                # Type 6=Ethernet, 71=IEEE 802.11 Wi-Fi; OperStatus 1=Up; exclude virtual tunnels
                if r.OperStatus == 1 and r.Type in (6, 71) and (r.InOctets > 0 or r.OutOctets > 0):
                    mac = bytes(r.PermanentPhysicalAddress[: min(8, r.PhysicalAddressLength)])
                    key = (r.Type, mac, r.InOctets, r.OutOctets)
                    if key not in seen:
                        seen.add(key)
                        total_in += int(r.InOctets)
                        total_out += int(r.OutOctets)
            now = time.monotonic()
            if self._prev_net is None:
                self._prev_net = (now, total_in, total_out)
                return 0.0, 0.0
            dt = max(0.05, now - self._prev_net[0])
            d_in = max(0, total_in - self._prev_net[1])
            d_out = max(0, total_out - self._prev_net[2])
            self._prev_net = (now, total_in, total_out)
            return d_in / dt, d_out / dt
        except Exception:
            return 0.0, 0.0
        finally:
            if tbl_ptr:
                try:
                    self._iphlp.FreeMibTable(tbl_ptr)
                except Exception:
                    pass

    def sample(self) -> dict:
        with self._lock:
            tm = self._read_traffic_monitor_shm()
            nv_pct, nv_temp, nv_pwr = self._native_nvml_gpu()

            cpu_pct = tm["cpu_pct"] if tm else self._native_cpu_percent()
            ram_pct = tm["ram_pct"] if tm else self._native_ram_percent()
            rom_pct = tm["hdd_pct"] if (tm and tm["hdd_pct"] > 0) else self._native_rom_percent()

            cpu_temp = tm["cpu_temp"] if tm else None
            cpu_power = tm["cpu_power"] if tm else None

            gpu_pct = (nv_pct if nv_pct is not None else (tm["gpu_pct"] if tm else 0.0))
            gpu_temp = (tm["gpu_temp"] if (tm and tm["gpu_temp"] is not None) else nv_temp)
            gpu_power = (tm["gpu_power"] if (tm and tm["gpu_power"] is not None) else nv_pwr)

            if tm:
                down_bps, up_bps = tm["down_bps"], tm["up_bps"]
            else:
                down_bps, up_bps = self._native_net_bps()

            return {
                "cpu_pct": int(round(cpu_pct)),
                "cpu_temp": cpu_temp,
                "cpu_power": cpu_power,
                "gpu_pct": int(round(gpu_pct or 0)),
                "gpu_temp": gpu_temp,
                "gpu_power": gpu_power,
                "ram_pct": int(round(ram_pct)),
                "rom_pct": int(round(rom_pct)),
                "net_down_bps": float(down_bps),
                "net_up_bps": float(up_bps),
                "tm_connected": bool(tm),
            }


# ==============================================================================
# 2. Weather Provider (Xi'an Chang'an District, 30 min silent cache)
# ==============================================================================

class WeatherProvider:
    """西安长安区静默天气缓存（Open-Meteo，无需 API Key，每 30 分钟后台刷新）。"""

    URL = (
        "https://api.open-meteo.com/v1/forecast"
        "?latitude=34.158&longitude=108.906"
        "&current=temperature_2m,relative_humidity_2m,apparent_temperature,wind_speed_10m,weather_code"
        "&daily=weather_code,temperature_2m_max,temperature_2m_min"
        "&forecast_days=3&timezone=Asia%2FShanghai"
    )
    WEEKDAYS = ("MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN")

    def __init__(self):
        self._lock = threading.Lock()
        self._temp_c: Optional[int] = None
        self._feels_c: Optional[int] = None
        self._humidity: Optional[int] = None
        self._wind_kmh: Optional[int] = None
        self._icon: str = "cloud_sun"
        self._cond: str = "CLOUDY"
        self._daily: list[dict] = []
        self._stop_event = threading.Event()
        self._thread = threading.Thread(target=self._run, name="WeatherWorker", daemon=True)
        self._thread.start()

    def stop(self):
        self._stop_event.set()

    def get(self) -> tuple[Optional[int], str]:
        with self._lock:
            return self._temp_c, self._icon

    def get_forecast(self) -> dict:
        with self._lock:
            return {
                "temp_c": self._temp_c,
                "feels_c": self._feels_c,
                "humidity": self._humidity,
                "wind_kmh": self._wind_kmh,
                "icon": self._icon,
                "cond": self._cond,
                "daily": list(self._daily),
            }

    @staticmethod
    def _map_wmo(code: int) -> str:
        if code in (0, 1):
            return "sun"
        if code == 2:
            return "cloud_sun"
        if code in (3, 45, 48):
            return "cloud"
        if code in (71, 73, 75, 77, 85, 86):
            return "snow"
        if code in (95, 96, 99):
            return "storm"
        return "rain"

    @staticmethod
    def _map_cond_text(icon: str) -> str:
        return {
            "sun": "SUNNY",
            "cloud_sun": "PARTLY",
            "cloud": "CLOUDY",
            "rain": "RAINY",
            "storm": "STORM",
            "snow": "SNOW",
        }.get(icon, "CLOUDY")

    def _run(self):
        while not self._stop_event.is_set():
            ok = False
            try:
                r = requests.get(self.URL, timeout=6)
                if r.status_code == 200:
                    payload = r.json()
                    cur = payload.get("current", {})
                    daily_raw = payload.get("daily", {})
                    if "temperature_2m" in cur:
                        temp = int(round(float(cur["temperature_2m"])))
                        feels = (
                            int(round(float(cur["apparent_temperature"])))
                            if "apparent_temperature" in cur
                            else temp
                        )
                        hum = (
                            int(round(float(cur["relative_humidity_2m"])))
                            if "relative_humidity_2m" in cur
                            else None
                        )
                        wind = (
                            int(round(float(cur["wind_speed_10m"])))
                            if "wind_speed_10m" in cur
                            else None
                        )
                        icon = self._map_wmo(int(cur.get("weather_code", 2)))

                        daily_list = []
                        times = daily_raw.get("time") or []
                        codes = daily_raw.get("weather_code") or []
                        tmax = daily_raw.get("temperature_2m_max") or []
                        tmin = daily_raw.get("temperature_2m_min") or []
                        for idx in range(min(3, len(times), len(tmax), len(tmin))):
                            if idx == 0:
                                day_lbl = "TDY"
                            elif idx == 1:
                                day_lbl = "TOM"
                            else:
                                try:
                                    dt_obj = datetime.strptime(times[idx], "%Y-%m-%d")
                                    day_lbl = self.WEEKDAYS[dt_obj.weekday()]
                                except Exception:
                                    day_lbl = f"D+{idx}"
                            d_icon = self._map_wmo(int(codes[idx])) if idx < len(codes) else icon
                            daily_list.append({
                                "day": day_lbl,
                                "icon": d_icon,
                                "hi": int(round(float(tmax[idx]))),
                                "lo": int(round(float(tmin[idx]))),
                            })

                        with self._lock:
                            self._temp_c = temp
                            self._feels_c = feels
                            self._humidity = hum
                            self._wind_kmh = wind
                            self._icon = icon
                            self._cond = self._map_cond_text(icon)
                            self._daily = daily_list
                        ok = True
            except Exception:
                pass
            self._stop_event.wait(timeout=1800.0 if ok else 90.0)


# ==============================================================================
# 3. AI Quota Provider (TrafficMonitor AIMonitorPlugin real_quota.json)
# ==============================================================================

class AIQuotaProvider:
    """读取 TrafficMonitor 插件 real_quota.json，实时推算 5h/1w 百分比与重置倒计时。"""

    CANDIDATE_PATHS = [
        p for p in [
            os.path.join(os.environ.get("TRAFFICMONITOR_PLUGINS_DIR", ""), "real_quota.json")
            if os.environ.get("TRAFFICMONITOR_PLUGINS_DIR") else "",
            r"C:\UserAPP\TrafficMonitor_V1.84.1_x64\TrafficMonitor\plugins\real_quota.json",
            os.path.join(os.path.expanduser("~"), ".gemini", "antigravity", "scratch", "trafficmonitor-ai-plugin", "real_quota.json"),
        ] if p
    ]
    SYNC_SCRIPT = os.path.join(
        os.environ.get("TRAFFICMONITOR_PLUGINS_DIR") or r"C:\UserAPP\TrafficMonitor_V1.84.1_x64\TrafficMonitor\plugins",
        "sync_real_quotas.py",
    )

    def __init__(self):
        self._last_read = 0.0
        self._last_sync_attempt = 0.0
        self._cached_raw: dict = {}
        self._cached_mtime = 0.0
        self._refresh_from_disk()

    def _refresh_from_disk(self):
        best_raw = None
        best_mtime = 0.0
        for p in self.CANDIDATE_PATHS:
            if os.path.exists(p):
                try:
                    mt = os.path.getmtime(p)
                    if mt >= best_mtime:
                        with open(p, "r", encoding="utf-8") as f:
                            best_raw = json.load(f)
                        best_mtime = mt
                except Exception:
                    continue
        if best_raw is not None:
            self._cached_raw = best_raw
            self._cached_mtime = best_mtime
        self._maybe_trigger_fallback_sync(self._cached_mtime, self._cached_raw)

    @staticmethod
    def _fmt_hhmm(sec: int) -> str:
        if sec <= 0:
            return "00:00"
        h = sec // 3600
        m = (sec % 3600) // 60
        return f"{h:02d}:{m:02d}"

    @staticmethod
    def _parse_week_desc(desc: str) -> str:
        # e.g. "5天23小时" -> "5D23H", "18小时" -> "0D18H"
        if not desc:
            return "--"
        m_d = re.search(r"(\d+)\s*天", desc)
        m_h = re.search(r"(\d+)\s*小时", desc)
        if m_d and m_h:
            return f"{int(m_d.group(1))}D{int(m_h.group(1)):02d}H"
        if m_h:
            return f"0D{int(m_h.group(1)):02d}H"
        m_m = re.search(r"(\d+)\s*分", desc)
        if m_m:
            return f"0H{int(m_m.group(1)):02d}M"
        return desc[:6].upper()

    @classmethod
    def _fmt_week_reset(cls, reset_at: int, now_ts: int, fallback_desc: str) -> str:
        if reset_at > 0:
            sec = max(0, reset_at - now_ts)
            days = sec // 86400
            hours = (sec % 86400) // 3600
            mins = (sec % 3600) // 60
            if days > 0:
                return f"{days}D{hours:02d}H"
            return f"{hours}H{mins:02d}M"
        return cls._parse_week_desc(fallback_desc)

    def _maybe_trigger_fallback_sync(self, mtime: float, raw: dict):
        now = time.time()
        agy_ok = bool(raw.get("agy_connected", False)) if raw else False
        stale = (mtime <= 0.0) or (now - mtime > 75.0) or (not agy_ok and (now - mtime > 30.0))
        if stale and (now - self._last_sync_attempt > 45.0):
            self._last_sync_attempt = now
            script = self.SYNC_SCRIPT
            if not os.path.exists(script):
                script = os.path.join(
                    os.path.expanduser("~"),
                    ".gemini",
                    "antigravity",
                    "scratch",
                    "trafficmonitor-ai-plugin",
                    "sync_real_quotas.py",
                )
            if os.path.exists(script):
                def _bg():
                    try:
                        si = subprocess.STARTUPINFO()
                        si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
                        subprocess.run(
                            [sys.executable, script],
                            startupinfo=si,
                            creationflags=subprocess.CREATE_NO_WINDOW,
                            timeout=22,
                            check=False,
                        )
                    except Exception:
                        pass
                threading.Thread(target=_bg, daemon=True).start()

    def get(self) -> dict:
        now_m = time.monotonic()
        if now_m - self._last_read >= 2.0 or not self._cached_raw:
            self._last_read = now_m
            self._refresh_from_disk()

        d = self._cached_raw
        now_ts = int(time.time())

        oai_ok = bool(d.get("cdx_connected", False))
        cdx_5h_rem = int(d.get("cdx_5h_remaining", 0)) if oai_ok else 0
        cdx_1w_rem = int(d.get("cdx_1w_remaining", 0)) if oai_ok else 0
        cdx_5h_at = int(d.get("cdx_5h_reset_at") or d.get("cdx_reset_at") or 0)
        cdx_1w_at = int(d.get("cdx_1w_reset_at") or 0)
        cdx_5h_reset = self._fmt_hhmm(max(0, cdx_5h_at - now_ts)) if (oai_ok and cdx_5h_at > 0) else "--:--"
        cdx_1w_reset = self._fmt_week_reset(cdx_1w_at, now_ts, d.get("cdx_1w_reset_desc", "")) if oai_ok else "--"

        ggl_ok = bool(d.get("agy_connected", False))
        agy_5h_rem = int(d.get("agy_5h_remaining", 0)) if ggl_ok else 0
        agy_1w_rem = int(d.get("agy_1w_remaining", 0)) if ggl_ok else 0
        agy_5h_at = int(d.get("agy_5h_reset_at") or d.get("agy_reset_at") or 0)
        agy_1w_at = int(d.get("agy_1w_reset_at") or 0)
        if ggl_ok:
            agy_5h_reset = self._fmt_hhmm(max(0, agy_5h_at - now_ts)) if agy_5h_at > 0 else ("READY" if agy_5h_rem >= 100 else "--:--")
            agy_1w_reset = self._fmt_week_reset(agy_1w_at, now_ts, d.get("agy_1w_reset_desc", ""))
        else:
            agy_5h_reset = "--:--"
            agy_1w_reset = "--"

        return {
            "oai_connected": oai_ok,
            "oai_5h_pct": max(0, min(100, cdx_5h_rem)),
            "oai_5h_reset": cdx_5h_reset,
            "oai_wk_pct": max(0, min(100, cdx_1w_rem)),
            "oai_wk_reset": cdx_1w_reset,
            "ggl_connected": ggl_ok,
            "ggl_5h_pct": max(0, min(100, agy_5h_rem)),
            "ggl_5h_reset": agy_5h_reset,
            "ggl_wk_pct": max(0, min(100, agy_1w_rem)),
            "ggl_wk_reset": agy_1w_reset,
        }


# ==============================================================================
# 4. Audio Spectrum & SMTC Media Provider (按需启停 WASAPI FFT + SMTC 歌名)
# ==============================================================================

class AudioSpectrumProvider:
    """通过 Windows SMTC 获取正在播放曲目，仅在音频页激活时采集 WASAPI 环回频谱 FFT。"""

    NUM_BANDS = 20

    def __init__(self):
        self._lock = threading.Lock()
        self._title = "NO AUDIO PLAYING"
        self._is_playing = False
        self._bands = [0.0] * self.NUM_BANDS
        self._peaks = [0.0] * self.NUM_BANDS
        self._audio_active = False
        self._stop_event = threading.Event()
        self._audio_wake = threading.Event()

        self._smtc_thread = threading.Thread(target=self._run_smtc, name="SMTCWorker", daemon=True)
        self._smtc_thread.start()

        self._fft_thread = threading.Thread(target=self._run_fft, name="WASAPIFFTWorker", daemon=True)
        self._fft_thread.start()

    def set_audio_capture_active(self, active: bool):
        active = bool(active)
        if active != self._audio_active:
            self._audio_active = active
            self._audio_wake.set()

    def stop(self):
        self._stop_event.set()
        self._audio_wake.set()

    def get(self) -> tuple[str, bool, list[float], list[float]]:
        with self._lock:
            return self._title, self._is_playing, list(self._bands), list(self._peaks)

    def _run_smtc(self):
        if not SMTC_AVAILABLE:
            return

        async def _poll():
            mgr = None
            while not self._stop_event.is_set():
                try:
                    if mgr is None:
                        mgr = await _SMTCManager.request_async()
                    sess = mgr.get_current_session()
                    if sess:
                        pb = sess.get_playback_info()
                        playing = pb.playback_status == _SMTCStatus.PLAYING
                        props = await sess.try_get_media_properties_async()
                        t = (props.title or "").strip() if props else ""
                        a = (props.artist or "").strip() if props else ""
                        if t and a and a.lower() not in t.lower():
                            label = f"{a} - {t}"
                        else:
                            label = t or a or "MEDIA READY"
                    else:
                        playing = False
                        label = "NO AUDIO PLAYING"
                    with self._lock:
                        self._title = label
                        self._is_playing = playing
                except Exception:
                    mgr = None
                await asyncio.sleep(1.2)

        try:
            asyncio.run(_poll())
        except Exception:
            pass

    def _run_fft(self):
        if not PYAUDIO_AVAILABLE:
            return

        pa = None
        stream = None
        rate = 48000
        channels = 2
        chunk = 1024
        fft_size = 4096
        fft_window = np.hanning(fft_size).astype(np.float32)
        ring = np.zeros(fft_size, dtype=np.float32)
        smoothed = np.zeros(self.NUM_BANDS, dtype=np.float32)
        peaks = np.zeros(self.NUM_BANDS, dtype=np.float32)
        gain_ref = 0.08
        current_dev_name = ""
        last_dev_check = 0.0

        def _close_stream():
            nonlocal stream, pa
            if stream is not None:
                try:
                    stream.stop_stream()
                    stream.close()
                except Exception:
                    pass
                stream = None
            if pa is not None:
                try:
                    pa.terminate()
                except Exception:
                    pass
                pa = None

        while not self._stop_event.is_set():
            if not self._audio_active:
                _close_stream()
                ring.fill(0.0)
                smoothed.fill(0.0)
                peaks.fill(0.0)
                with self._lock:
                    self._bands = [0.0] * self.NUM_BANDS
                    self._peaks = [0.0] * self.NUM_BANDS
                self._audio_wake.wait(timeout=0.5)
                self._audio_wake.clear()
                continue

            try:
                now = time.monotonic()
                if stream is None or (now - last_dev_check > 4.0):
                    last_dev_check = now
                    tmp_pa = pa or pyaudio.PyAudio()
                    wasapi = tmp_pa.get_host_api_info_by_type(pyaudio.paWASAPI)
                    out_dev = tmp_pa.get_device_info_by_index(wasapi["defaultOutputDevice"])
                    lb_dev = out_dev
                    if not out_dev.get("isLoopbackDevice", False):
                        for lb in tmp_pa.get_loopback_device_info_generator():
                            if out_dev["name"] in lb["name"]:
                                lb_dev = lb
                                break
                    if lb_dev["name"] != current_dev_name or stream is None:
                        if stream is not None:
                            stream.stop_stream()
                            stream.close()
                            stream = None
                        pa = tmp_pa
                        current_dev_name = lb_dev["name"]
                        rate = int(lb_dev["defaultSampleRate"])
                        channels = max(1, min(2, int(lb_dev["maxInputChannels"])))
                        stream = pa.open(
                            format=pyaudio.paFloat32,
                            channels=channels,
                            rate=rate,
                            input=True,
                            frames_per_buffer=chunk,
                            input_device_index=lb_dev["index"],
                        )
                    elif pa is None:
                        tmp_pa.terminate()

                avail = stream.get_read_available()
                if avail < chunk:
                    # 静音或等待期间平滑跌落，保证无阻塞、不抖动
                    smoothed *= 0.85
                    peaks = np.maximum(smoothed, peaks - 0.025)
                    with self._lock:
                        self._bands = smoothed.tolist()
                        self._peaks = peaks.tolist()
                    time.sleep(0.045)
                    continue

                # 丢弃堆积旧缓冲，只取最新一帧降低延迟
                while avail >= chunk * 2:
                    stream.read(chunk, exception_on_overflow=False)
                    avail -= chunk
                raw = stream.read(chunk, exception_on_overflow=False)
                samples = np.frombuffer(raw, dtype=np.float32)
                if channels > 1:
                    samples = samples.reshape(-1, channels).mean(axis=1)
                if len(samples) != chunk:
                    continue

                ring = np.roll(ring, -chunk)
                ring[-chunk:] = samples

                rms = float(np.sqrt(np.mean(samples * samples)))
                if rms < 1e-4:
                    smoothed *= 0.84
                    peaks = np.maximum(smoothed, peaks - 0.025)
                else:
                    # 4096 点滑窗 FFT (df≈11.7Hz@48kHz)，低频前两根柱也有充足频点
                    spec = np.abs(np.fft.rfft(ring * fft_window)) / (fft_size * 0.25)
                    freqs = np.fft.rfftfreq(fft_size, 1.0 / rate)
                    df = rate / float(fft_size)
                    edges = np.geomspace(50.0, min(14000.0, rate * 0.45), self.NUM_BANDS + 1)
                    raw_bands = np.zeros(self.NUM_BANDS, dtype=np.float32)
                    for b in range(self.NUM_BANDS):
                        mask = (freqs >= edges[b]) & (freqs < edges[b + 1])
                        if np.any(mask):
                            val = float(np.max(spec[mask]))
                        else:
                            fc = 0.5 * (edges[b] + edges[b + 1])
                            bin_idx = max(1, min(len(spec) - 1, int(round(fc / max(1e-3, df)))))
                            val = float(spec[bin_idx])
                        boost = 1.0 + 0.045 * b
                        raw_bands[b] = math.log1p(val * 10.0 * boost)

                    cur_max = float(np.max(raw_bands))
                    gain_ref = max(0.32, gain_ref * 0.97 + cur_max * 0.03)
                    norm = np.clip(raw_bands / gain_ref, 0.0, 1.0)
                    # 平滑阻尼，兼顾低频律动感与 STN 点阵屏观感稳定
                    smoothed = np.where(norm > smoothed, smoothed * 0.45 + norm * 0.55, smoothed * 0.78 + norm * 0.22)
                    peaks = np.maximum(smoothed, peaks - 0.024)

                with self._lock:
                    self._bands = smoothed.tolist()
                    self._peaks = peaks.tolist()
            except Exception:
                _close_stream()
                time.sleep(0.5)

        _close_stream()


# ==============================================================================
# 5. Windows AI Notification Listener (识别多款 AI 工具与四态语义，触发 10 秒屏显提醒)
# ==============================================================================

from ai_alert_ui import classify_ai_notification


class AINotificationListener:
    """监听 Windows 系统通知中心的 Toast 消息，精准区分各家 AI 品牌及中断/输入/提问/完成四态。"""

    def __init__(self, on_ai_alert: Callable[[dict], None]):
        self._on_ai_alert = on_ai_alert
        self._stop_event = threading.Event()
        self._seen_ids: set[int] = set()
        self._initialized = False
        self._thread = threading.Thread(target=self._run, name="NotifListenerWorker", daemon=True)
        self._thread.start()

    def stop(self):
        self._stop_event.set()

    def _run(self):
        if not NOTIF_LISTENER_AVAILABLE:
            return

        async def _poll():
            ul = _NotifListener.current
            status = await ul.request_access_async()
            if status != _NotifAccessStatus.ALLOWED:
                return
            while not self._stop_event.is_set():
                try:
                    notifs = await ul.get_notifications_async(_NotifKinds.TOAST)
                    current_ids = set()
                    for n in list(notifs):
                        nid = int(n.id)
                        current_ids.add(nid)
                        if self._initialized and nid not in self._seen_ids:
                            self._seen_ids.add(nid)
                            app_name = ""
                            aumid = ""
                            try:
                                ai = n.app_info
                                if ai:
                                    try:
                                        app_name = ai.display_info.display_name or ""
                                    except Exception:
                                        pass
                                    try:
                                        aumid = ai.app_user_model_id or ""
                                    except Exception:
                                        pass
                            except Exception:
                                pass

                            texts = []
                            try:
                                vis = n.notification.visual if n.notification else None
                                if vis:
                                    for b in vis.bindings:
                                        for t in b.get_text_elements():
                                            if t.text:
                                                texts.append(t.text)
                            except Exception:
                                pass

                            parsed = classify_ai_notification(app_name, aumid, texts)
                            if parsed is not None:
                                try:
                                    self._on_ai_alert(parsed)
                                except Exception:
                                    pass
                    if not self._initialized:
                        self._seen_ids = current_ids
                        self._initialized = True
                    else:
                        self._seen_ids &= current_ids
                except Exception:
                    pass
                await asyncio.sleep(0.8)

        try:
            asyncio.run(_poll())
        except Exception:
            pass


# ==============================================================================
# 6. Global Market & Finance Provider (Tencent + Sina + CoinGecko, 按需拉取缓存)
# ==============================================================================

class MarketDataProvider:
    """按需拉取全球指数、重点美/港/A股企业、汇率黄金与加密货币及 18 日 K 线数据。"""

    # (display_key, label, tencent_s_code, kline_code, category, full_name)
    STOCK_DEFS = [
        # 8 大全球指数
        ("SSE", "SSE", "s_sh000001", "sh000001", "index", "SHANGHAI COMP"),
        ("CSI300", "CSI3", "s_sh000300", "sh000300", "index", "CSI 300"),
        ("IXIC", "IXIC", "s_usIXIC", "us.IXIC", "index", "NASDAQ COMP"),
        ("SPX", "SPX", "s_usINX", "us.INX", "index", "S&P 500"),
        ("SZSE", "SZSE", "s_sz399001", "sz399001", "index", "SHENZHEN COMP"),
        ("HSI", "HSI", "s_hkHSI", "hkHSI", "index", "HANG SENG"),
        ("HSTECH", "HSTC", "s_hkHSTECH", "", "index", "HANG SENG TECH"),
        ("DJI", "DJI", "s_usDJI", "", "index", "DOW JONES"),
        # 12 家重点企业 (美股科技 + 芯片/EV + 中国/港股核心)
        ("NVDA", "NVDA", "s_usNVDA", "usNVDA.OQ", "corp", "NVIDIA CORP"),
        ("AAPL", "AAPL", "s_usAAPL", "usAAPL.OQ", "corp", "APPLE INC"),
        ("MSFT", "MSFT", "s_usMSFT", "usMSFT.OQ", "corp", "MICROSOFT"),
        ("GOOGL", "GOOG", "s_usGOOGL", "usGOOGL.OQ", "corp", "ALPHABET"),
        ("TSLA", "TSLA", "s_usTSLA", "usTSLA.OQ", "corp", "TESLA INC"),
        ("AMZN", "AMZN", "s_usAMZN", "usAMZN.OQ", "corp", "AMAZON"),
        ("META", "META", "s_usMETA", "", "corp", "META PLATFORMS"),
        ("AMD", "AMD", "s_usAMD", "", "corp", "AMD INC"),
        ("0700", "0700", "s_hk00700", "hk00700", "corp", "TENCENT HK"),
        ("9988", "9988", "s_hk09988", "", "corp", "ALIBABA HK"),
        ("600519", "MOUT", "s_sh600519", "sh600519", "corp", "KWEICHOW MOUTAI"),
        ("300750", "CATL", "s_sz300750", "sz300750", "corp", "CATL BATTERY"),
    ]

    KLINE_KEYS = (
        "SSE", "CSI300", "IXIC", "SPX", "SZSE", "HSI",
        "NVDA", "AAPL", "MSFT", "GOOGL", "TSLA", "AMZN", "0700", "600519", "300750",
    )

    def __init__(self):
        self._lock = threading.Lock()
        self._active = False
        self._stop_event = threading.Event()
        self._wake = threading.Event()
        self._quotes: dict[str, dict] = {}
        self._klines: dict[str, list[dict]] = {}
        self._last_quote_ts = 0.0
        self._last_kline_ts = 0.0
        self._last_sync_ok = False

        self._thread = threading.Thread(target=self._run, name="MarketDataWorker", daemon=True)
        self._thread.start()

    def set_active(self, active: bool):
        active = bool(active)
        changed = active != self._active
        self._active = active
        if active and changed:
            self._wake.set()

    def stop(self):
        self._stop_event.set()
        self._wake.set()
        if self._thread.is_alive():
            self._thread.join(timeout=1.0)

    def get(self) -> dict:
        with self._lock:
            return {
                "quotes": {k: dict(v) for k, v in self._quotes.items()},
                "klines": {k: list(v) for k, v in self._klines.items()},
                "ok": self._last_sync_ok,
                "ts": self._last_quote_ts,
            }

    def fetch_once(self, include_klines: bool = True):
        """单次同步所有公开行情与 K 线数据（可用于立即刷新或测试）。"""
        quotes: dict[str, dict] = {}
        hdr = {"User-Agent": "Mozilla/5.0"}

        # 1. Tencent 批量指数与企业报价
        try:
            q_codes = ",".join(t[2] for t in self.STOCK_DEFS) + ",whUSDCNY,whEURCNY"
            r = requests.get(f"https://qt.gtimg.cn/q={q_codes}", headers=hdr, timeout=5)
            if r.status_code == 200:
                code_map = {t[2]: t for t in self.STOCK_DEFS}
                for line in r.text.strip().splitlines():
                    if "=" not in line:
                        continue
                    lhs, rhs = line.split("=", 1)
                    sym = lhs.replace("v_", "").strip()
                    vals = rhs.strip().strip('";').split("~")
                    if sym in code_map and len(vals) >= 6:
                        key, short_lbl, _, _, cat, fname = code_map[sym]
                        try:
                            price = float(vals[3])
                            chg_pct = float(vals[5])
                            if price > 0:
                                quotes[key] = {
                                    "key": key,
                                    "label": short_lbl,
                                    "name": fname,
                                    "cat": cat,
                                    "price": price,
                                    "chg_pct": chg_pct,
                                }
                        except Exception:
                            pass
                    elif sym == "whEURCNY" and len(vals) >= 15:
                        try:
                            price = float(vals[3])
                            pct = float(vals[14]) if vals[14] else 0.0
                            if price > 0:
                                quotes["EUR"] = {
                                    "key": "EUR",
                                    "label": "EUR",
                                    "name": "EUR / CNY",
                                    "cat": "macro",
                                    "price": price,
                                    "chg_pct": pct,
                                }
                        except Exception:
                            pass
        except Exception:
            pass

        # 2. Sina 离岸汇率 / 伦敦黄金 / 原油
        try:
            r = requests.get(
                "https://hq.sinajs.cn/list=fx_susdcnh,hf_XAU,hf_CL",
                headers={"Referer": "https://finance.sina.com.cn", "User-Agent": "Mozilla/5.0"},
                timeout=5,
            )
            if r.status_code == 200:
                for line in r.text.strip().splitlines():
                    if "hq_str_fx_susdcnh=" in line:
                        vals = line.split("=", 1)[1].strip().strip('";').split(",")
                        if len(vals) > 10 and vals[1]:
                            p = float(vals[1])
                            pct = float(vals[10]) if vals[10] else 0.0
                            quotes["CNH"] = {"key": "CNH", "label": "CNH", "name": "USD / CNH", "cat": "macro", "price": p, "chg_pct": pct}
                    elif "hq_str_hf_XAU=" in line:
                        vals = line.split("=", 1)[1].strip().strip('";').split(",")
                        if len(vals) >= 8 and vals[0] and vals[7]:
                            p, prev = float(vals[0]), float(vals[7])
                            pct = ((p - prev) / prev * 100.0) if prev > 0 else 0.0
                            quotes["GOLD"] = {"key": "GOLD", "label": "GOLD", "name": "SPOT GOLD", "cat": "macro", "price": p, "chg_pct": pct}
                    elif "hq_str_hf_CL=" in line:
                        vals = line.split("=", 1)[1].strip().strip('";').split(",")
                        if len(vals) >= 8 and vals[0] and vals[7]:
                            p, prev = float(vals[0]), float(vals[7])
                            pct = ((p - prev) / prev * 100.0) if prev > 0 else 0.0
                            quotes["OIL"] = {"key": "OIL", "label": "OIL", "name": "WTI CRUDE", "cat": "macro", "price": p, "chg_pct": pct}
        except Exception:
            pass

        # 3. CoinGecko BTC / ETH
        try:
            r = requests.get(
                "https://api.coingecko.com/api/v3/simple/price?ids=bitcoin,ethereum&vs_currencies=usd&include_24hr_change=true",
                headers=hdr,
                timeout=5,
            )
            if r.status_code == 200:
                cg = r.json()
                if "bitcoin" in cg:
                    quotes["BTC"] = {
                        "key": "BTC", "label": "BTC", "name": "BITCOIN USD", "cat": "macro",
                        "price": float(cg["bitcoin"]["usd"]),
                        "chg_pct": float(cg["bitcoin"].get("usd_24h_change", 0.0)),
                    }
                if "ethereum" in cg:
                    quotes["ETH"] = {
                        "key": "ETH", "label": "ETH", "name": "ETHEREUM USD", "cat": "macro",
                        "price": float(cg["ethereum"]["usd"]),
                        "chg_pct": float(cg["ethereum"].get("usd_24h_change", 0.0)),
                    }
        except Exception:
            pass

        if quotes:
            with self._lock:
                self._quotes.update(quotes)
                self._last_quote_ts = time.monotonic()
                self._last_sync_ok = True

        # 4. 18 日 K 线与趋势折线（用于指数趋势、重点企业迷你折线与 K 线图）
        if include_klines:
            kl_map: dict[str, list[dict]] = {}
            k_defs = {t[0]: t[3] for t in self.STOCK_DEFS if t[0] in self.KLINE_KEYS and t[3]}
            for key, kcode in k_defs.items():
                if self._stop_event.is_set():
                    break
                try:
                    r = requests.get(
                        f"https://web.ifzq.gtimg.cn/appstock/app/fqkline/get?param={kcode},day,,,18,qfq",
                        headers=hdr,
                        timeout=4,
                    )
                    if r.status_code == 200:
                        data = (r.json().get("data") or {}).get(kcode) or {}
                        days = data.get("qfqday") or data.get("day") or []
                        bars = []
                        for row in days[-18:]:
                            if len(row) >= 6:
                                bars.append({
                                    "o": float(row[1]),
                                    "c": float(row[2]),
                                    "h": float(row[3]),
                                    "l": float(row[4]),
                                    "v": float(row[5]),
                                })
                        if len(bars) >= 4:
                            kl_map[key] = bars
                except Exception:
                    continue
            if kl_map:
                with self._lock:
                    self._klines.update(kl_map)
                    self._last_kline_ts = time.monotonic()

    def _run(self):
        while not self._stop_event.is_set():
            if not self._active:
                self._wake.wait(timeout=1.0)
                self._wake.clear()
                continue
            now = time.monotonic()
            need_q = (now - self._last_quote_ts) >= 45.0 or not self._quotes
            need_k = (now - self._last_kline_ts) >= 300.0 or not self._klines
            if need_q:
                self.fetch_once(include_klines=need_k)
            self._wake.wait(timeout=10.0)
            self._wake.clear()
