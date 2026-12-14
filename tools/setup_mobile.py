"""Deploy the prototype LAN gateway, preserving model containers."""
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ADB = str(Path.home() / 'AppData/Local/Android/Sdk/platform-tools/adb.exe')
SERIAL = '1f25a7cf58fbe098'


def adb(*args):
    return subprocess.run([ADB, '-s', SERIAL, *args], check=True, capture_output=True, text=True, encoding='utf-8', errors='replace')


adb('push', str(ROOT / 'apps/meeting/mobile_gateway.py'), '/home/sinz/meeting-app/mobile_gateway.py')
adb('push', str(ROOT / 'deployments/mobile/rk3588-meeting-mobile.service'), '/etc/systemd/system/rk3588-meeting-mobile.service')
adb('shell', 'systemctl daemon-reload; systemctl enable --now rk3588-meeting-mobile.service; systemctl restart rk3588-meeting-mobile.service')
adb('forward', 'tcp:8091', 'tcp:8091')
print(adb('shell', 'systemctl is-active rk3588-meeting-mobile.service').stdout.strip())
print('Prototype mobile gateway ready; no App authentication per user requirement.')
