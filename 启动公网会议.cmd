@echo off
setlocal
title RK3588 Public Meeting
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\windows\Start-RK3588.ps1" -NoOpen
if errorlevel 1 (
  pause
  exit /b 1
)
start "" "https://47.104.9.105/"
