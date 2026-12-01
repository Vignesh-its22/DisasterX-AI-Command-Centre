@echo off
setlocal
title DisasterX AI Launcher
set "PYTHON=%~dp0deep-learning\venv\Scripts\python.exe"
if not exist "%PYTHON%" (
  echo Project Python environment was not found: %PYTHON%
  pause
  exit /b 1
)
"%PYTHON%" "%~dp0run_agritwin.py"
if errorlevel 1 pause
