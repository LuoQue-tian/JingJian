@echo off
cd /d "%~dp0"
python -B -X utf8 -m pipeline.production_desk
if errorlevel 1 pause
