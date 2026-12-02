@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Python environment missing. See README.md for setup.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -u run_experiments.py
if errorlevel 1 (
  echo Experiment failed. Read the message above.
  pause
  exit /b 1
)
start "" "%~dp0results\report.html"
pause
