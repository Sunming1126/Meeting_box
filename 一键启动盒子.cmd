@echo off
setlocal
title RK3588 - Desktop and Qwen NPU
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\windows\Start-RK3588.ps1"
if errorlevel 1 (
  echo.
  echo Startup failed. See the message above.
  pause
  exit /b 1
)
timeout /t 3 >nul
