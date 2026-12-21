@echo off
cd /d "%~dp0.."
python -B -m pipeline.taskboard --open
if errorlevel 1 pause

