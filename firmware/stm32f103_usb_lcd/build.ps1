$ErrorActionPreference = 'Stop'

function Resolve-ArmTool($name) {
    $cmd = Get-Command $name -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }

    $candidates = @(
        "C:\UserAPP\STM32CubeCLT_1.18.0\GNU-tools-for-STM32\bin\$name",
        "C:\ST\STM32CubeCLT_1.18.0\GNU-tools-for-STM32\bin\$name",
        "C:\ST\STM32CubeCLT\GNU-tools-for-STM32\bin\$name"
    )
    foreach ($p in $candidates) {
        if (Test-Path $p) { return $p }
    }
    $clt = Get-ChildItem -Path "C:\ST", "C:\UserAPP" -Filter $name -Recurse -Depth 4 -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($clt) { return $clt.FullName }
    throw "Cannot locate $name. Add arm-none-eabi-gcc to PATH or install STM32CubeCLT."
}

$gcc = Resolve-ArmTool 'arm-none-eabi-gcc.exe'
$objcopy = Resolve-ArmTool 'arm-none-eabi-objcopy.exe'
$size = Resolve-ArmTool 'arm-none-eabi-size.exe'

Push-Location $PSScriptRoot
try {
    New-Item -ItemType Directory -Force -Path "build" | Out-Null
    $lib = "third_party/libopencm3"
    $libSrcs = @(
        "$lib/lib/usb/usb.c",
        "$lib/lib/usb/usb_control.c",
        "$lib/lib/usb/usb_standard.c",
        "$lib/lib/stm32/st_usbfs_v1.c",
        "$lib/lib/stm32/common/st_usbfs_core.c",
        "$lib/lib/stm32/common/rcc_common_all.c"
    )

    & $gcc -Wall -Wextra -mcpu=cortex-m3 -mthumb -Os -DSTM32F1 `
        -ffunction-sections -fdata-sections `
        "-I$lib/include" `
        "-Wl,-T,src/usb_lcd.ld" "-Wl,--gc-sections" `
        --specs=nosys.specs -nostartfiles `
        -o "build/usb_lcd.elf" "src/usb_lcd.c" @libSrcs
    if ($LASTEXITCODE -ne 0) { throw "Firmware build failed" }

    & $objcopy -O binary "build/usb_lcd.elf" "build/usb_lcd.bin"
    & $objcopy -O ihex "build/usb_lcd.elf" "build/usb_lcd.hex"
    & $size "build/usb_lcd.elf"

    # Also build minimal hardware self-test firmware (no USB stack)
    & $gcc -Wall -Wextra -mcpu=cortex-m3 -mthumb -Os -DSTM32F1 `
        -ffunction-sections -fdata-sections `
        "-Wl,-T,src/lcd_selftest.ld" "-Wl,--gc-sections" `
        --specs=nosys.specs -nostartfiles `
        -o "build/lcd_selftest.elf" "src/lcd_selftest.c"
    if ($LASTEXITCODE -ne 0) { throw "Self-test build failed" }
    & $objcopy -O binary "build/lcd_selftest.elf" "build/lcd_selftest.bin"

    Write-Host "[OK] Built build/usb_lcd.{elf,bin,hex} and build/lcd_selftest.{elf,bin}"
} finally {
    Pop-Location
}
