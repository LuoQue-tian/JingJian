@echo off
cd /d "%~dp0"
python -B -X utf8 -m pipeline.runtime_check
if errorlevel 1 pause
