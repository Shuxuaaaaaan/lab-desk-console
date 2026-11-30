<div align="center">

<img src="app_icon.png" alt="Lab Desk Console Icon" width="88" />

# Lab Desk Console · 工位桌面智能中控与 USB 点阵副屏系统

**PyQt6 极简暗黑悬浮中控台 + 米家屏幕挂灯本地控制 + STM32F103 128×64 USB 点阵副屏（软硬件一体开源工程）**

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![PyQt6](https://img.shields.io/badge/UI-PyQt6-41CD52?logo=qt&logoColor=white)
![STM32F103](https://img.shields.io/badge/MCU-STM32F103C8T6-03234B?logo=stmicroelectronics&logoColor=white)
![libopencm3](https://img.shields.io/badge/USB_CDC-libopencm3-0ea5e9)
![Windows](https://img.shields.io/badge/OS-Windows_10%2F11-0078D6?logo=windows11&logoColor=white)

</div>

---

专为实验室、科研工位与桌面极简党打造的**软硬件一体桌面智能控制中心**。项目整合 **Windows 悬浮控制台上位机**、**TrafficMonitor 共享内存硬件桥接插件** 与 **STM32F103C8T6 + ST7920 128×64 USB 副屏固件**，兼顾米家挂灯局域网毫秒级直连、47 种点阵副屏视效、多 AI 编程助手状态接管、循环番茄专注与英语六级词汇记忆。

<div align="center">
  <img src="docs/images/real_desk_showcase.jpg" alt="工位实拍：上位机悬浮台与 STM32 128x64 点阵副屏同屏联动" width="96%" />
</div>

<br />

<div align="center">
  <img src="docs/images/desktop_console.png" alt="Lab Desk Console 悬浮控制面板展示" width="96%" />
</div>

---

## ✨ 核心特性总览

### 1. 🖥️ STM32 USB 点阵副屏（7 大常驻页 + 40 扩展视效 + 官方矢量提醒）

- **单选常驻 / 多选智能轮播**：支持独立配置**每个页面的停留秒数**（`3s ~ 120s`）与**出现轮次频率**（`1` = 每轮展示，`N` = 每 `N` 轮展示 1 次），进入多子页或翻面卡片时自动从第 `1` 帧开始同步播放。
- **AI 编程助手全屏接管提醒**：通过 WinRT 通知监听识别 **Claude Code**、**OpenAI Codex / ChatGPT**、**Google Gemini / Antigravity** 等助手状态，在点阵屏渲染官方模型矢量徽标与四态差异化呼吸节奏（紧急中断 `STOP!` · 等待输入 `INPUT` · 向你提问 `ASK ?` · 任务完成 `DONE`）。
- **番茄钟 & 健康矢量提醒**：集成 Google Material Symbols 矢量图标，区分 `POMODORO FOCUS` / `POMODORO BREAK` / `HEALTH MOVE!` 三种提醒卡片。
- **Auto 自动背光与平滑转场**：支持“点阵背光跟随屏幕挂灯亮度 (`Auto`)”，切换页面时采用滑动 / 溶解过渡动画，锁屏自动熄屏或切入低功耗锁屏时钟页。

<div align="center">
  <img src="docs/images/lcd_core_and_alerts.png" alt="128x64 核心常驻页与官方矢量全屏提醒" width="96%" />
</div>

### 2. 🎨 40+ 扩展视觉场景（Demoscene · 音频律动 · 金融行情 · CET-6 背词）

| 分类 | 精选场景 | 数据源与技术细节 |
| :--- | :--- | :--- |
| **科幻几何 & 机械算法** | `3D 线框` · `李萨如曲线` · `曲速星海` · `雷达扫描` · `反应堆核心` · `数字雨时钟` · `生命游戏` · `黑洞吸积盘` · `夜行列车` · `像素鱼缸` · `机械齿轮` · `心跳监护` | 纯软件 1-bit 光栅化实时生成，局部差分推送 |
| **音乐律动 & 播放器** | `镜像声浪` · `环形声波` · `黑胶唱片` · `复古卡带` · `3D 瀑布流` · `律动方块墙` | WASAPI 系统回环声卡实时 20 频段 FFT + SMTC 媒体歌名同步 |
| **全球金融行情 & 市场** | `全球重要指数` · `重点美港A股` · `分时焦点` · `专业 18 日 K 线` · `汇率黄金 BTC` · `行情跑马灯` | 按需静默拉取全球股指、科技股、黄金原油与汇率走势 |
| **英语六级 CET-6 记忆** | `六级单词卡 (先回忆后翻面)` · `三词速记` · `拼写缺字自测` · `高频词组` · `易混词辨析` · `词根派生` | 内置核心词库 + 每日后台更新词汇记忆队列 |

<div align="center">
  <img src="docs/images/lcd_extras_gallery.png" alt="128x64 扩展场景与英语六级记忆页面集锦" width="96%" />
</div>

### 3. 💡 米家屏幕挂灯 1S / Pro 本地直连与智能自动化

- **零云端纯本地直连**：实现纯 Python MiIO UDP `54321` AES 加密协议（[lan_client.py](lan_client.py)），局域网延迟 `< 5ms`，亮度 `1%~100%`、色温 `2700K~6500K`（`100K` 步进）与 **工作 / 学习 / 娱乐 / 休息** 四组预设一键切换。
- **系统状态无感联动**（[monitors_automation.py](monitors_automation.py)）：
  - **离开自动息屏**：Windows 锁屏时自动关闭挂灯并在副屏播放极简告别动画，解锁回座自动欢迎并恢复照明。
  - **全屏游戏降暗**：自动识别全屏游戏（屏蔽常见截图工具，防止误触发），自动降低挂灯亮度防反光，退出即刻恢复。
  - **摄像头智能补光**：检测到视频会议 / 摄像头被占用时自动拉高补光亮度，结束通话后无缝还原。

### 4. ⏱️ 循环番茄钟、久坐追踪与硬件遥测

- **对称双行计时卡片**：支持滚轮微调或点击胶囊预设**学习/休息/久坐**目标分钟数；自动在专注与休息阶段循环切换。
- **真实键鼠久坐判断**：结合 Win32 `GetLastInputInfo()` 检测是否真的坐在桌前办公，离开电脑超过阈值自动暂停并清零累计，避免“回座位就弹久坐”。
- **双通道系统遥测**（[telemetry_providers.py](telemetry_providers.py) & [trafficmonitor_bridge/](trafficmonitor_bridge/)）：优先通过 C++ 插件 `LabDeskBridge.dll` 从 **TrafficMonitor** 共享内存读取全量传感器（含 CPU/GPU 实时功耗、温度、磁盘与网速）；未挂载插件时无缝降级为 `NVML + iphlpapi + Win32 API` 原生零依赖采集。

---

## 🏗️ 系统架构、硬件接线与 USB CDC 协议

仓库现已将原独立的 **STM32F103 128×64 USB 副屏硬件工程** 完整合并至 [`firmware/stm32f103_usb_lcd/`](firmware/stm32f103_usb_lcd/)，固件端与上位机采用同一套精简二进制帧协议与双缓冲局部刷新引擎：

<div align="center">
  <img src="docs/images/system_architecture_wiring.png" alt="系统架构、STM32 接线图与 USB CDC 协议总览" width="96%" />
</div>

<br />

<div align="center">
  <img src="docs/images/hardware_pcb_photos.jpg" alt="STM32F103C8T6 洞洞板焊接与 12864B 背面合体实拍" width="96%" />
</div>

> 📌 详细引脚定义（含 `PA8` 三极管背光驱动说明）、协议字节格式、独立测试工具及 ST-Link 烧录命令请参阅：👉 **[STM32 固件与接线文档](firmware/stm32f103_usb_lcd/README.md)**

---

## 📁 仓库目录结构

```text
lab_desk_console/
├── main.py                              # 应用入口、系统托盘图标与全局事件调度中心
├── config_manager.py                    # 线程安全配置管理（防抖异步写盘）
├── config.example.json                  # 配置文件模板（复制为 config.json 填入设备信息）
├── requirements.txt                     # Python 依赖清单
│
├── ui_console.py                        # 344px 极简暗黑悬浮中控台主窗口（含设置页与轮播抽屉）
├── ui_components.py                     # 自定义 Qt 控件库（圆角卡片、平滑滑块、时长/轮次胶囊）
│
├── device_lightbar.py                   # 米家屏幕挂灯异步控制队列与状态缓存
├── lan_client.py                        # MiIO UDP 54321 纯 Python AES 本地局域网客户端
│
├── device_lcd.py                        # STM32 点阵副屏串口驱动、CRC32 封包与动态轮播调度
├── lcd_ui.py                            # 128×64 核心像素引擎（字体、核心 7 页、转场动画）
├── lcd_extras.py                        # 40+ 扩展视觉场景与六级词库同步渲染器
├── ai_alert_ui.py                       # AI 模型官方矢量标志 & 定时器全屏提示卡片渲染
├── cet6_vocab.json                      # 英语六级本地词库缓存
│
├── telemetry_providers.py               # 硬件状态、气象、金融行情、WASAPI 频谱、AI 通知监听
├── timer_manager.py                     # 番茄钟与智能久坐监测状态机
├── monitors_automation.py               # 锁屏、全屏游戏与摄像头占用后台监听
│
├── trafficmonitor_bridge/               # TrafficMonitor C++ 共享内存桥接插件源码
│   ├── LabDeskBridge.cpp                # 采集硬件功耗/温度/网速并导出至 Shared Memory
│   ├── PluginInterface.h                # TrafficMonitor 插件 SDK 头文件
│   └── build.bat                        # Zig C++ 一键编译为 LabDeskBridge.dll
│
├── firmware/stm32f103_usb_lcd/          # 【已合并】STM32F103C8T6 + ST7920 USB 副屏完整下位机工程
│   ├── README.md                        # 硬件接线图、协议定义、编译烧录详细教程
│   ├── build.ps1                        # PowerShell 一键调用 arm-none-eabi-gcc 编译脚本
│   ├── src/                             # usb_lcd.c、lcd_selftest.c 与 STM32F103 链接脚本
│   ├── third_party/libopencm3/          # 精简裁剪的 libopencm3 STM32F1 + USB CDC 核心库
│   └── tools/                           # 脱离主控台的独立调试脚本与 Tkinter 测试工具
│
├── docs/images/                         # README 展示截图、像素实拍模拟图与接线架构图
├── run.bat / run_debug.bat              # 桌面端静默启动 / 前台调试启动脚本
└── start_silent.vbs / register_shortcut.py # 开机自启脚本与开始菜单 AppUserModelID 注册
```

---

## 🚀 快速部署与使用

### 1. 准备 Python 环境与依赖

推荐使用 **Windows 10 / 11 + Python 3.12**：

```bash
git clone https://github.com/Shuxuaaaaaan/lab-desk-console.git
cd lab-desk-console

# 安装依赖（支持可选的音频频谱捕获与 WinRT 通知联动）
pip install -r requirements.txt
```

### 2. 配置设备连接信息

将配置模板复制为 `config.json`（已被 `.gitignore` 忽略，防止个人局域网 IP 和设备 Token 误提交）：

```powershell
Copy-Item config.example.json config.json
```

打开 `config.json` 或在程序右上角 `⚙ 设置` 面板中填写：
- **`lightbar.ip` / `lightbar.token`**：米家屏幕挂灯局域网 IP 与 32 位十六进制 Token（可按常规 MiIO 方式提取）。
- **`lcd.port`**：默认 `"AUTO"` 会自动匹配 STM32 USB CDC 设备（`VID=0x0483, PID=0x5740`），无串口设备时软件面板仍可正常独立运行。

### 3. 启动中控台

- **正常驻留托盘**：双击 `run.bat`（或配置开机自启），托盘区将出现极简浅色灯泡图标：
  - **左键单击**：呼出 / 隐藏悬浮中控台；支持按住顶部空白区拖拽位置。
  - **右键菜单**：快捷开关挂灯、切换开机自启、退出程序。
- **调试查看日志**：双击 `run_debug.bat` 或运行 `python main.py`。

### 4. 可选：编译 STM32 副屏固件 & TrafficMonitor 插件

```powershell
# 1) 编译 STM32F103C8T6 USB 点阵副屏固件（需安装 arm-none-eabi-gcc / STM32CubeCLT）
cd firmware/stm32f103_usb_lcd
.\build.ps1

# 2) 编译 TrafficMonitor 硬件共享内存桥接插件（需 Zig 0.14+ 编译器）
cd ../../trafficmonitor_bridge
.\build.bat
```

---

## 📜 开源许可

- 上位机与固件应用代码遵循 [MIT](https://opensource.org/licenses/MIT) 协议开放学习与二次开发。
- `firmware/stm32f103_usb_lcd/third_party/libopencm3/` 遵循其原始 `LGPL-3.0 / GPL-3.0` 开源许可证（详见该目录内许可文件）。
