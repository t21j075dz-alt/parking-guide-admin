@echo off
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" admin_vision_server.py
) else (
  python admin_vision_server.py
)
pause
