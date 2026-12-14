@echo off
ssh -F "%~dp0deployments\public\ssh_config" rk3588-box
pause
