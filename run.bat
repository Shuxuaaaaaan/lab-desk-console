@echo off
chcp 65001 >nul
title 实验室工位桌面控制台启动中...

cd /d "%~dp0"

echo 正在后台静默启动中控台...
start "" pythonw main.py

echo.
echo 控制台已在任务栏右下角托盘驻留运行！
timeout /t 2 >nul
