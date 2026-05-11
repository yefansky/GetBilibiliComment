@echo off
setlocal

cd /d "%~dp0.."

echo [1/2] Installing requirements...
python -m pip install -r requirements.txt
if errorlevel 1 (
  echo Failed to install requirements.
  pause
  exit /b 1
)

echo [2/2] Starting Flask app for local check...
python docker/app.py

endlocal
