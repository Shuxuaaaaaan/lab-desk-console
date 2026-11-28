@echo off
set "PATH=C:\Users\Shuxuan\bin\zig_full\zig-x86_64-windows-0.16.0;%PATH%"
zig c++ -shared -std=c++17 -O2 -I. LabDeskBridge.cpp -ladvapi32 -luser32 -o LabDeskBridge.dll
if %ERRORLEVEL% neq 0 exit /b %ERRORLEVEL%
copy /Y LabDeskBridge.dll "C:\UserAPP\TrafficMonitor_V1.84.1_x64\TrafficMonitor\plugins\LabDeskBridge.dll"
