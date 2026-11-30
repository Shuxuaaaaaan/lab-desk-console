# STM32F103 128×64 USB 点阵副屏固件

基于 **STM32F103C8T6 + ST7920 128×64 单色点阵液晶 + libopencm3 USB CDC** 开发的桌搭 USB 副屏下位机工程。无需额外 USB 转串口芯片，直接通过芯片原生 USBFS 全速接口枚举为虚拟串口（VID `0x0483` / PID `0x5740`），配合上行帧差算法实现低延迟桌面动态渲染与背光无级调光。

<div align="center">
  <img src="../../docs/images/hardware_pcb_photos.jpg" alt="STM32F103C8T6 载板焊接与 12864B V2.0 直插合体实拍" width="96%" />
</div>

---

## 🔌 硬件接线表（STM32F103C8T6 ↔ ST7920 12864）

| ST7920 液晶引脚 | 功能说明 | STM32F103 引脚 | 备注 |
| :--- | :--- | :--- | :--- |
| **RS (CS)** | 串行片选信号 | `PB9` | 推挽输出 |
| **R/W (SID/DATA)** | 串行数据线 | `PB8` | 推挽输出 |
| **E (SCLK/CLK)** | 串行时钟线 | `PB7` | 推挽输出 |
| **PSB** | 串并口选择 | `PB6` | 固件上电拉低，固定启用串行通信 |
| **RST** | 液晶硬复位 | `PB5` | 上电延时拉高复位 |
| **BLA / BLK** | 背光 PWM 调光 | `PA8` (`TIM1_CH1`) | 1 kHz PWM（`0 ~ 100`）；建议经限流电阻 + NPN 三极管扩流驱动背光，勿由 IO 直接承受大电流 |
| **USB D- / D+** | 原生 USB 通信 | `PA11` / `PA12` | 固件内置 `PA12` 上电软件重枚举，插线即认 |
| **SWDIO / SWCLK** | 烧录调试接口 | `PA13` / `PA14` | ST-Link / DAP-Link 烧录 |

---

## 🛠️ 固件编译与烧录

### 环境依赖
- **ARM GCC 工具链**：`arm-none-eabi-gcc`（已安装 **STM32CubeCLT** 或将其加入 `PATH` 即可）
- **依赖库**：已裁剪内置 `third_party/libopencm3/`（仅保留 Cortex-M3 / USB / STM32F1 必需文件，保留原 LGPLv3 / GPLv3 协议声明）

### 一键编译

```powershell
cd firmware/stm32f103_usb_lcd
.\build.ps1
```

编译产物默认输出至 `firmware/stm32f103_usb_lcd/build/`（已配置 `.gitignore` 不追踪二进制）：
- `usb_lcd.elf` / `usb_lcd.bin` / `usb_lcd.hex`：USB 点阵副屏正式固件
- `lcd_selftest.elf` / `lcd_selftest.bin`：裸机上电自检固件（不走 USB，在屏幕打印测试文字并执行背光呼吸灯，方便验证接线）

### 烧录示例

```bash
# 方式 A：STM32CubeProgrammer CLI / ST-Link
STM32_Programmer_CLI -c port=SWD -w build/usb_lcd.bin 0x08000000 -v -rst

# 方式 B：OpenOCD + ST-Link
openocd -f interface/stlink.cfg -f target/stm32f103x.cfg -c "program build/usb_lcd.elf verify reset exit"
```

---

## 📡 USB CDC 精简二进制协议

固件将 STM32 模拟为 USB CDC 虚拟串口设备（建议打开参数 `921600, 8N1`，实际吞吐不受 UART 波特率限制）。所有文本命令以 `\n` 结尾，响应以 `\r\n` 结尾。

### 1. 握手检测 `PING`

```text
Host  ->  PING\n
MCU   <-  OK PONG\r\n
```

### 2. 发送整帧画面与背光 `FRAME`

`FRAME\n` 后紧跟 **1029 字节二进制负载**：

```text
+------------+--------------+--------------------+------------------+
|  FRAME\n   |  亮度 (1 B)  |  点阵像素 (1024 B) |  CRC32 (4 B LE)  |
|  6 bytes   |   0 ~ 100    | 128×64, MSB first  |  IEEE CRC-32/LE  |
+------------+--------------+--------------------+------------------+
```

- **点阵编码**：逐行从上到下（`y = 0..63`），每行 16 字节（`x = 0..127`），高位在左，置 `1` 表示点亮/反色置位。
- **校验范围**：`CRC32` 使用标准 IEEE CRC-32（与 Python `zlib.crc32` 一致），计算范围为 **1 字节亮度 + 1024 字节点阵**，不含 `FRAME\n` 头。
- **差分渲染优化**：固件内置 `previous_frame[1024]` 双缓冲与邻近脏块合并逻辑，仅向 ST7920 CGRAM 发送发生变化的字区块；实测局部更新约 `15 fps`（整屏随机噪声约 `191 ms/帧`）。

#### 返回状态码
- `OK FRAME\r\n`：校验通过、背光与画面已刷新
- `ERR CRC32\r\n`：CRC32 校验失败，本帧丢弃
- `ERR BRIGHT\r\n`：亮度值大于 100
- `ERR COMMAND\r\n`：未识别的 ASCII 指令
- `ERR TIMEOUT\r\n`：二进制帧接收中途卡顿超过约 2 秒（可随后发送 `PING\n` 恢复）

#### Python 发送最小示例

```python
import struct, zlib, serial

brightness = 65
pixels = bytes(1024)  # 128x64 monochrome bitmap
payload = bytes([brightness]) + pixels
packet = b"FRAME\n" + payload + struct.pack("<I", zlib.crc32(payload))

with serial.Serial("COM9", 921600, timeout=5) as ser:
    ser.write(packet)
    print(ser.readline())  # b'OK FRAME\r\n'
```

---

## 🧪 独立测试工具 (`tools/`)

脱离主中控台时，也可直接用 `tools/` 下的脚本调试硬件屏幕：
- **`send_frame.py`**：发送默认测试图或任意图片至点阵屏
  ```bash
  python tools/send_frame.py --port COM9 --brightness 70 path/to/image.png
  ```
- **`animate_logo.py`**：循环播放呼吸旋转动画测试刷新率
- **`standalone_console.py`**（或双击 `launch_console.cmd`）：独立 Tkinter 小工具，支持图片二值化、本地视频实时串流、文字渲染及简易系统监控
