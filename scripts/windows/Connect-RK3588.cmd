@echo off
setlocal
title RK3588 - sinz - USB SSH
set "ADB=C:\Users\sun\AppData\Local\Android\Sdk\platform-tools\adb.exe"
"%ADB%" -s 1f25a7cf58fbe098 get-state >nul 2>&1
if errorlevel 1 (
  echo RK3588 is not connected. Check USB power and cable.
  pause
  exit /b 1
)
"%ADB%" -s 1f25a7cf58fbe098 forward tcp:2222 tcp:22
if errorlevel 1 (
  echo Could not create the USB SSH tunnel.
  pause
  exit /b 1
)
echo Connecting to RK3588 through USB. Enter the sinz password when prompted.
"C:\Windows\System32\OpenSSH\ssh.exe" -o "UserKnownHostsFile=%~dp0rk3588_known_hosts" -o StrictHostKeyChecking=yes -o ServerAliveInterval=30 -o ServerAliveCountMax=3 -p 2222 sinz@127.0.0.1
if errorlevel 1 pause
