"""Prepare project-owned AVD metadata/data, independent of other projects."""
import os
import subprocess
from pathlib import Path
root = Path(__file__).resolve().parents[1]
home = root / 'tests/mobile/emulator'
home.mkdir(exist_ok=True)
env = {**os.environ, 'JAVA_HOME': r'C:\Users\sun\develop\android-studio\jbr', 'ANDROID_AVD_HOME': str(home)}
if not (home / 'RK3588_Meeting_QA.ini').exists():
    p = subprocess.run([r'C:\Users\sun\AppData\Local\Android\Sdk\cmdline-tools\latest\bin\avdmanager.bat',
        'create', 'avd', '-n', 'RK3588_Meeting_QA', '-p', str(home / 'RK3588_Meeting_QA.avd'),
        '-k', 'system-images;android-36;google_apis;x86_64', '-d', 'pixel_7'],
        input='no\n', env=env, capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode:
        raise RuntimeError(p.stdout + p.stderr)
config = home / 'RK3588_Meeting_QA.avd/config.ini'
entries = dict(line.split('=', 1) for line in config.read_text().splitlines() if '=' in line)
entries.update({'hw.ramSize': '2048', 'disk.dataPartition.size': '2G', 'hw.keyboard': 'yes'})
config.write_text('\n'.join(f'{k}={v}' for k,v in entries.items()) + '\n')
print('Project-owned Android 16 AVD ready: RK3588_Meeting_QA')
