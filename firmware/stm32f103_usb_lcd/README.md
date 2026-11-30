# STM32F103 128x64 USB 点阵副屏固件

基于 `STM32F103C8T6 + ST7920 128x64` 液晶与 `libopencm3` 实现的 USB 副屏固件。通过芯片原生 USBFS 接口枚举为 CDC 虚拟串口（`VID 0x0483` / `PID 0x5740`），无需额外 USB 转串口芯片；固件内置双缓冲脏块差分刷新（局部变化实测约 `15 fps`）及 `TIM1_CH1` 背光 PWM 调光。

![硬件焊接与合体实拍](../../docs/images/hardware_pcb_photos.png)

## 硬件接线（STM32F103C8T6 <-> ST7920）

| ST7920 引脚 | 功能 | STM32 引脚 | 说明 |
| :--- | :--- | :--- | :--- |
| `RS` (`CS`) | 串行片选 | `PB9` | 推挽输出 |
| `R/W` (`DATA`) | 串行数据 | `PB8` | 推挽输出 |
| `E` (`CLK`) | 串行时钟 | `PB7` | 推挽输出 |
| `PSB` | 串并口选择 | `PB6` | 固件上电拉低，固定串行模式 |
| `RST` | 硬件复位 | `PB5` | 上电延时拉高复位 |
| `BLA` / `BLK` | 背光 PWM | `PA8` (`TIM1_CH1`) | 1 kHz PWM（`0..100` 映射 `CCR1 = val * 10`）；建议经限流电阻与 NPN 三极管驱动背光 |
| `USB D-` / `D+` | USBFS 数据 | `PA11` / `PA12` | 启动时控制 `PA12` 软件重枚举 |
| `SWDIO` / `SWCLK` | 调试烧录 | `PA13` / `PA14` | ST-Link / DAP-Link 接口 |

## 编译与烧录

需要 `arm-none-eabi-gcc`（加入 `PATH` 或安装 STM32CubeCLT）。`third_party/libopencm3/` 已按 STM32F1 + USB CDC 实际编译依赖裁剪内置。

```powershell
cd firmware\stm32f103_usb_lcd
.\build.ps1
```

产物输出至 `build/`（已忽略）：
- `usb_lcd.elf` / `usb_lcd.bin` / `usb_lcd.hex`：USB 副屏正式固件（`text` 段约 `6.4 KB`）
- `lcd_selftest.elf` / `lcd_selftest.bin`：裸机接线自检固件（不走 USB，上电打印测试文字并执行 `PA8` 呼吸灯）

```bash
# STM32CubeProgrammer
STM32_Programmer_CLI -c port=SWD -w build/usb_lcd.bin 0x08000000 -v -rst

# OpenOCD
openocd -f interface/stlink.cfg -f target/stm32f103x.cfg -c "program build/usb_lcd.elf verify reset exit"
```

## USB CDC 二进制协议

虚拟串口打开参数建议 `921600, 8N1`。文本命令以 `\n` 结尾，响应以 `\r\n` 结尾。

### 命令列表

1. **握手**：`PING\n` -> `OK PONG\r\n`
2. **发送帧**：`FRAME\n` 后紧接 **1029 字节二进制数据**：

```text
+------------+------------------+---------------------------+--------------------+
| FRAME\n    | 亮度 (1 B)       | 1-bit 点阵数据 (1024 B)   | IEEE CRC32 (4 B LE)|
| 6 bytes    | uint8 (0..100)   | 128x64, 每行16B, MSB居左  | crc32(亮度 + 点阵) |
+------------+------------------+---------------------------+--------------------+
```

每帧发送后应等待 `OK FRAME\r\n` 再发送下一帧。

### 错误码

- `ERR CRC32\r\n`：CRC32 校验失败，本帧丢弃
- `ERR BRIGHT\r\n`：亮度值大于 100
- `ERR COMMAND\r\n`：未识别命令
- `ERR TOO LONG\r\n`：命令缓冲区溢出
- `ERR TIMEOUT\r\n`：二进制接收中断超过约 `2 s`，可发送 `PING\n` 恢复

### 最小发送示例

```python
import struct, zlib, serial

brightness = 65
pixels = bytes(1024)
payload = bytes([brightness]) + pixels
packet = b"FRAME\n" + payload + struct.pack("<I", zlib.crc32(payload))

with serial.Serial("COM9", 921600, timeout=5) as ser:
    ser.write(packet)
    print(ser.readline())  # b'OK FRAME\r\n'
```

## 独立调试工具 (`tools/`)

- `send_frame.py`：发送测试图或指定图片，`python tools/send_frame.py --port COM9 --brightness 70 [图片路径]`
- `animate_logo.py`：循环发送动画帧以测试刷新率
- `standalone_console.py` / `launch_console.cmd`：独立 Tkinter 测试台，支持图片二值化、本地视频串流、文字排版及 `psutil` 简易系统监控（需安装 `opencv-python` 与 `psutil`）
