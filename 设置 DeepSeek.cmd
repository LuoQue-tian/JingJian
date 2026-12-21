@echo off
cd /d "%~dp0"
python -B -X utf8 -m pipeline.subtitle_desk --settings
if errorlevel 1 pause
