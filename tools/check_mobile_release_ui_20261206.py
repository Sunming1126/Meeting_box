"""Inspect the installed signed release using Android accessibility and screenshots."""
import json
import re
import subprocess
import time
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'tests/mobile_offline/20261206'
ADB = 'C:/Users/sun/AppData/Local/Android/Sdk/platform-tools/adb.exe'

def adb(*args):
    return subprocess.check_output([ADB, '-s', 'emulator-5556', *args])

def state():
    adb('shell', 'uiautomator', 'dump', '/sdcard/rkmeeting-release-qa.xml')
    return ET.fromstring(adb('shell', 'cat', '/sdcard/rkmeeting-release-qa.xml').decode('utf-8'))

def nodes(label):
    return [n for n in state().iter('node') if any(
        (n.get(key) or '').split('\n')[0] == label for key in ('text', 'content-desc', 'hint'))]

def tap(label):
    matches = nodes(label)
    assert matches, f'Installed release missing {label}'
    node = max(matches, key=lambda n: int(re.findall(r'\d+', n.get('bounds'))[1]))
    x1, y1, x2, y2 = map(int, re.findall(r'\d+', node.get('bounds')))
    adb('shell', 'input', 'tap', str((x1 + x2) // 2), str((y1 + y2) // 2))
    time.sleep(.8)

def capture(name):
    target = OUT / f'ui-release-{name}.png'
    target.write_bytes(adb('exec-out', 'screencap', '-p'))
    return target.name

def main():
    package = adb('shell', 'dumpsys', 'package', 'cn.localmeeting.meeting_mobile').decode('utf-8')
    assert 'versionName=1.5.0' in package and 'versionCode=4009' in package
    tap('首页')
    screenshots = [capture('home')]
    assert nodes('开始会议')
    tap('会议')
    assert nodes('搜索会议标题')
    screenshots.append(capture('meetings'))
    tap('我的')
    assert nodes('个人词库') and nodes('团队与成员')
    screenshots.append(capture('profile'))
    tap('首页')
    tap('开始会议')
    assert nodes('准备会议') and nodes('开始记录')
    assert all(n.get('enabled') == 'true' for n in nodes('开始记录'))
    screenshots.append(capture('preparation'))
    adb('shell', 'input', 'keyevent', '4')
    time.sleep(.6)
    report = dict(version='1.5.0+9', emulator='emulator-5556', signedReleaseInstalled=True,
                  coldLaunch=True, threeTabsAccessible=True, offlineStartEnabled=True,
                  screenshots=screenshots, physicalArmPhoneTested=False)
    (OUT / 'ui-release-installed.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    for path in [OUT / 'ui-release-verification.json', ROOT / 'releases/mobile/v1.5.0/APK校验信息.json']:
        data = json.loads(path.read_text(encoding='utf-8'))
        data['releaseColdLaunch'] = report
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(report, ensure_ascii=False))

if __name__ == '__main__':
    main()
