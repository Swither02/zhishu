@echo off
cd /d "%~dp0"
chcp 65001 >nul
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" -X utf8 stop_zhishu.py
) else (
    python -X utf8 stop_zhishu.py
)
if errorlevel 1 (
    pause
    exit /b 1
)
exit /b 0
