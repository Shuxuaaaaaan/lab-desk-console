@echo off
chcp 65001 >nul
title 实验室工位桌面控制台 (前台调试模式)

cd /d "%~dp0"

echo ==============================================
echo  实验室工位桌面控制台 (Lab Desk Console) - 调试运行
echo ==============================================
echo.

python main.py

pause
