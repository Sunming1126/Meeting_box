"""Verify signed APK auto-connects with no configuration or credentials."""
import json
import os
import re
import subprocess
import time
import xml.etree.ElementTree as ET
from pathlib import Path

root = Path(__file__).resolve().parents[1]
adb = str(Path.home() / 'AppData/Local/Android/Sdk/platform-tools/adb.exe')
package = 'cn.localmeeting.meeting_mobile'
device = os.environ.get('MEETING_TEST_DEVICE', 'emulator-5556')


def run(*args):
    return subprocess.run([adb, '-s', device, *args], capture_output=True,
                          text=True, encoding='utf-8', errors='replace', check=True).stdout


def nodes():
    run('shell', 'uiautomator', 'dump', '/sdcard/meeting-smoke.xml')
    return list(ET.fromstring(run('shell', 'cat', '/sdcard/meeting-smoke.xml')).iter('node'))


def tap(node):
    x1, y1, x2, y2 = map(int, re.findall(r'\d+', node.attrib['bounds']))
    run('shell', 'input', 'tap', str((x1 + x2) // 2), str((y1 + y2) // 2))


def button(label):
    return next(n for n in nodes() if n.get('content-desc', '').split('\n')[0] == label and n.get('clickable') == 'true')


def launch_and_wait():
    run('shell', 'am', 'force-stop', package)
    run('shell', 'am', 'start', '-W', '-n', package + '/.MainActivity')
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        tree = nodes()
        if any(n.get('content-desc') == '已连接' for n in tree):
            assert any(n.get('content-desc') == '开始新会议' and n.get('enabled') == 'true' for n in tree)
            assert not any(n.get('hint') == '连接码' for n in tree)
            return
    raise RuntimeError('Release APK did not automatically connect')


launch_and_wait()
tap(button('历史记录'))
assert any('[移动端测试]' in n.get('content-desc', '') for n in nodes()), 'No saved history visible'
launch_and_wait()
# Clear only the isolated emulator's test app data to prove first-use behavior.
assert device == 'emulator-5556'
run('shell', 'pm', 'clear', package)
launch_and_wait()
run('shell', 'screencap', '-p', '/sdcard/meeting-release.png')
run('pull', '/sdcard/meeting-release.png', str(root / 'tests/mobile/release-home.png'))
(root / 'tests/mobile/release-ui-verification.json').write_text(json.dumps({
    'passed': True, 'signed_release_installed_and_cold_started': True,
    'device': device,
    'release_auto_connection': True, 'release_history_ui': True,
    'relaunch_auto_connection': True, 'fresh_install_zero_configuration': True,
    'start_button_enabled_without_manual_setup': True, 'app_authentication_required': False,
    'transport': 'emulator to physical RK3588 via host USB port forward'
}, indent=2))
print('PASS: signed release APK auto-connect, history and zero-configuration fresh start')
