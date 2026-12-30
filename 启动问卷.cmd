@echo off
setlocal
cd /d "%~dp0"
set PYTHONDONTWRITEBYTECODE=1
set SCOOP_DB=
set SCOOP_PORT=8826
where py >nul 2>nul
if errorlevel 1 (
  python -B server.py --lan --open
) else (
  py -3 -B server.py --lan --open
)
if errorlevel 1 pause
