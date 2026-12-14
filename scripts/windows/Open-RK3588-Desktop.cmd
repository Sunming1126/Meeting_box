@echo off
setlocal
title RK3588 - noVNC Desktop
set "ADB=C:\Users\sun\AppData\Local\Android\Sdk\platform-tools\adb.exe"
"%ADB%" -s 1f25a7cf58fbe098 get-state >nul 2>&1
if errorlevel 1 (
  echo RK3588 is not connected. Check USB power and cable.
  pause
  exit /b 1
)
"%ADB%" -s 1f25a7cf58fbe098 forward tcp:6080 tcp:6080
if errorlevel 1 (
  echo Could not create the desktop USB tunnel.
  pause
  exit /b 1
)
start "" "http://127.0.0.1:6080/vnc.html?autoconnect=true&resize=scale&reconnect=true&reconnect_delay=2000"
