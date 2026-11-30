@echo off
cd /d "%~dp0"
where zig >nul 2>nul
if %ERRORLEVEL% neq 0 (
    if exist "%USERPROFILE%\bin\zig_full\zig-x86_64-windows-0.16.0\zig.exe" (
        set "PATH=%USERPROFILE%\bin\zig_full\zig-x86_64-windows-0.16.0;%PATH%"
    ) else (
        echo [Error] zig compiler not found in PATH. Please install Zig 0.14+ and retry.
        exit /b 1
    )
)
zig c++ -shared -std=c++17 -O2 -I. LabDeskBridge.cpp -ladvapi32 -luser32 -o LabDeskBridge.dll
if %ERRORLEVEL% neq 0 exit /b %ERRORLEVEL%
if exist "C:\UserAPP\TrafficMonitor_V1.84.1_x64\TrafficMonitor\plugins\" (
    copy /Y LabDeskBridge.dll "C:\UserAPP\TrafficMonitor_V1.84.1_x64\TrafficMonitor\plugins\LabDeskBridge.dll"
)
echo [OK] Built LabDeskBridge.dll
