@echo off
cd /d "%~dp0.."
python -B -m pipeline.desk --open
if errorlevel 1 pause

