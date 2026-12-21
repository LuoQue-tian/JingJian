@echo off
cd /d "%~dp0"
if exist "release\JingJian-0.1.0-rc1-win64\JingJian.exe" (
  start "" "release\JingJian-0.1.0-rc1-win64\JingJian.exe"
  exit /b 0
)
where python >nul 2>nul
if errorlevel 1 (
  echo Please install Python 3.11 with Tcl/Tk, or use the portable ZIP.
  pause
  exit /b 1
)
python -B -X utf8 run_editor.py
if errorlevel 1 pause
