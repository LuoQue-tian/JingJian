@echo off
cd /d "%~dp0.."
python -B -m pipeline.planning --open
if errorlevel 1 pause
