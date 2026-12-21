@echo off
cd /d "%~dp0.."
echo F2 ^| Local preview only
echo [1] Resilient
echo [2] Intermittent
choice /c 12 /m "Build or resume"
if errorlevel 2 (python -B -m pipeline.executor Intermittent) else (python -B -m pipeline.executor Resilient)
pause
