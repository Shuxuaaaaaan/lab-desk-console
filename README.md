<div align="center">

<img src="app_icon.png" alt="Lab Desk Console" width="76" />

# Lab Desk Console

Windows 桌面悬浮中控台（PyQt6）+ 米家屏幕挂灯本地 MiIO 驱动 + STM32F103 128x64 USB 点阵副屏工程。

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![PyQt6](https://img.shields.io/badge/UI-PyQt6-41CD52?logo=qt&logoColor=white)
![STM32F103](https://img.shields.io/badge/MCU-STM32F103C8T6-03234B?logo=stmicroelectronics&logoColor=white)
![libopencm3](https://img.shields.io/badge/USB_CDC-libopencm3-0ea5e9)
![License](https://img.shields.io/badge/License-MIT-slate)

</div>

---

![桌面实拍](docs/images/real_desk_showcase.png)

## 概述

`lab-desk-console` 将桌面照明控制、硬件监控、计时提醒与外接 USB `128x64` 单色点阵副屏整合到单个系统托盘应用中（`344 px` 悬浮面板），仓库同时包含完整的 STM32 下位机源码与编译脚本（见 [`firmware/stm32f103_usb_lcd/`](firmware/stm32f103_usb_lcd/README.md)）。

![控制台界面](docs/images/desktop_console.png)

## 主要功能

- **屏幕挂灯本地控制**：基于本地 MiIO AES/UDP (`54321`) 协议直连米家屏幕挂灯 1S / Pro（`yeelink.light.lamp22` / `lamp15`），支持开关、亮度 (`1%~100%`)、色温 (`2700K~6500K`，`100K` 步进) 与 4 组预设场景。
- **桌面状态联动**：支持 Windows 锁屏熄灭与欢迎/告别动画、全屏游戏自动降暗（排除常见截图工具）、摄像头占用自动补光。
- **STM32 128x64 USB 副屏**：
  - **7 个核心页面**：时钟、硬件监控、番茄钟、像素桌宠、音频频谱、AI 额度 (`5h / 1w`)、天气预报。
  - **40 个扩展场景**：几何/物理动画、WASAPI 实时音频 FFT 可视化（含 SMTC 曲目名）、全球金融指数与 18 日 K 线图、CET-6 六级词汇记忆与拼写自测。
  - **自定义轮播调度**：支持单选常驻或多选轮播，可独立设定每页停留秒数 (`3~120s`) 与出现频率（每 `N` 轮展示 1 次）；进入多子页或翻面卡时自动从首帧同步播放。
  - **全屏接管提醒**：通过 WinRT 通知监听识别 Claude、OpenAI GPT/Codex、Google Gemini 状态并渲染矢量图标与四态呼吸曲线（`STOP!` / `INPUT` / `ASK ?` / `DONE`）；定时器支持 `FOCUS` / `BREAK` / `MOVE!` 三态提示。
- **硬件遥测接入**：优先通过 `Local\LabDeskTrafficStats` 共享内存读取 [TrafficMonitor](trafficmonitor_bridge/) 插件数据（CPU/GPU 占用、温度、功耗、内存、磁盘、网速）；无插件时回退至 `NVML` + `iphlpapi` + Win32 原生采集。
- **计时与健康追踪**：循环番茄钟（学习/休息自动切换）及基于 Win32 `GetLastInputInfo` 的活跃键鼠久坐计时，支持滚轮/菜单快捷调参。

## 副屏显示效果

![核心页面与全屏提醒](docs/images/lcd_core_and_alerts.png)

![扩展场景合集](docs/images/lcd_extras_gallery.png)

## 系统架构与硬件工程

![系统架构与接线协议](docs/images/system_architecture_wiring.png)

![STM32 硬件焊接与装配](docs/images/hardware_pcb_photos.png)

ST7920 接线引脚 (`PB5~PB9`)、`PA8` 三极管背光 PWM 驱动、USB CDC 二进制帧协议（`FRAME\n` + `1029B` + `CRC32`）、固件编译烧录及独立测试工具，详见 [`firmware/stm32f103_usb_lcd/README.md`](firmware/stm32f103_usb_lcd/README.md)。

## 快速开始

### 1. 安装依赖

支持 Windows 10/11，推荐 Python 3.12+：

```powershell
git clone https://github.com/Shuxuaaaaaan/lab-desk-console.git
cd lab-desk-console
pip install -r requirements.txt
```

### 2. 配置

从模板创建本地配置文件（`config.json` 已加入 `.gitignore`）：

```powershell
Copy-Item config.example.json config.json
```

在 `config.json` 或软件右上角设置页中配置参数：

| 配置节 | 字段 | 说明 |
| :--- | :--- | :--- |
| `lightbar` | `ip`, `token` | 挂灯局域网 IP 与 32 位十六进制 MiIO Token |
| `lcd` | `port`, `auto_brightness` | `"AUTO"` 自动识别 STM32 USB CDC (`0483:5740`)，或指定 `COMx` |
| `lcd` | `modes`, `mode_rules` | 启用的页面列表及 `{ "duration": 秒数, "every": 轮次 }` |
| `automation` | `screen_lock_sync`, `fullscreen_game_sync`, `camera_sync` | 各状态联动开关与目标亮度 |
| `timer` | `pomodoro_focus_minutes`, `pomodoro_break_minutes`, `sedentary_reminder_minutes` | 专注、休息与久坐默认分钟数 |

### 3. 运行

```powershell
# 后台托盘模式
.\run.bat

# 前台调试模式（输出日志）
.\run_debug.bat
```

- **托盘左键**：展开或收起悬浮控制面板。
- **托盘右键**：快捷开关挂灯、开机自启开关（调用 `start_silent.vbs`）、退出。

### 4. 可选组件编译

```powershell
# STM32F103C8T6 副屏固件（依赖 arm-none-eabi-gcc / STM32CubeCLT）
cd firmware\stm32f103_usb_lcd
.\build.ps1

# TrafficMonitor 硬件桥接插件（依赖 Zig 0.14+）
cd ..\..\trafficmonitor_bridge
.\build.bat
```

## 目录结构

```text
lab_desk_console/
├── main.py                              # 程序入口、托盘管理与事件调度
├── config_manager.py / config.example.json
├── ui_console.py / ui_components.py     # PyQt6 悬浮面板、设置页与微件库
├── device_lightbar.py / lan_client.py   # MiIO UDP AES 挂灯控制
├── device_lcd.py                        # 串口通信、CRC32 封包与轮播调度
├── lcd_ui.py / lcd_extras.py / ai_alert_ui.py
├── telemetry_providers.py               # 共享内存/Win32 监控、WASAPI FFT、天气、行情、WinRT 监听
├── timer_manager.py / monitors_automation.py
├── trafficmonitor_bridge/               # TrafficMonitor C++ 共享内存插件源码
├── firmware/stm32f103_usb_lcd/          # STM32F103 固件、精简 libopencm3 与独立调试工具
├── docs/images/                         # UI、点阵屏及硬件展示图
└── requirements.txt / run.bat / run_debug.bat / start_silent.vbs
```

## 许可证

上位机代码、TrafficMonitor 插件及固件源码（`usb_lcd.c`、`lcd_selftest.c`）采用 MIT 协议；`firmware/stm32f103_usb_lcd/third_party/libopencm3/` 遵循其原始 LGPL-3.0 / GPL-3.0 协议。
