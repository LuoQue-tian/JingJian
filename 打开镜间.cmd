@echo off
cd /d "%~dp0"
if "%~1"=="" (
  start "" pythonw.exe -B -X utf8 -m pipeline.dialogue_app
  exit /b
)
python -B -X utf8 -m pipeline.dialogue_app %*
if errorlevel 1 (
  if "%~1"=="" pause
  exit /b 1
)
