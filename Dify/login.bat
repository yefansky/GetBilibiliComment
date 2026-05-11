@echo off
chcp 65001 >nul
cd /d "%~dp0"

echo 正在启动 B 站 Cookie 获取器（图形界面）...
python cookie_getter.py %*

echo.
pause
