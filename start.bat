@echo off
chcp 65001 >nul
cd /d "%~dp0"

setlocal EnableDelayedExpansion

if "%~1"=="" (
  echo 未提供参数时，将提示输入 BV 号或视频页 URL。
  echo 也可直接: %~nx0 BV1xxxxxxxxxx
  echo 匿名不弹登录: %~nx0 BV1xxxxxxxxxx --no-login-gui
  echo.
  set /p TARGET=请输入 BV 或视频链接: 
  if "!TARGET!"=="" (
    echo 已取消。
    pause
    exit /b 1
  )
  python bilibili_comments.py "!TARGET!"
) else (
  python bilibili_comments.py %*
)

echo.
pause
