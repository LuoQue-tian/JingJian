@echo off
cd /d "%~dp0.."
python -B -m pipeline.environment --open
if errorlevel 1 (
 echo Check Python 3.11+ for Windows at https://www.python.org/downloads/windows/
 pause
)
