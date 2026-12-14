@echo off
cd /d "%~dp0"
if not exist ".app-venv\Scripts\python.exe" (
 echo Set up first: python -m venv .app-venv
 echo Then: .app-venv\Scripts\python.exe -m pip install -r backend\requirements-live.txt
 pause
 exit /b 1
)
.app-venv\Scripts\python.exe -m backend.live_interviewer
pause
