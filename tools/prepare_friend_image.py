"""Build a clean portable image from the saved baseline, not live container state."""
import shutil
import subprocess
from pathlib import Path

root = Path(__file__).resolve().parents[1]
stage = root / 'docker/portable/build-context'
stage.mkdir(parents=True, exist_ok=True)
for source, target in [
    ('docker/context/Dockerfile.update', 'Dockerfile'),
    ('apps/meeting/server.py', 'app/meeting/server.py'),
    ('apps/meeting/mobile_gateway.py', 'app/mobile_gateway.py'),
    ('docker/context/app/supervisor.py', 'app/supervisor.py'),
]:
    dest = stage / target
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text((root / source).read_text(encoding='utf-8-sig').replace('\r\n', '\n'), encoding='utf-8', newline='\n')
shutil.copytree(root / 'apps/meeting/web', stage / 'app/meeting/web', dirs_exist_ok=True)
adb = str(Path.home() / 'AppData/Local/Android/Sdk/platform-tools/adb.exe')
remote = '/home/sinz/meeting-docker/portable-build-20261127'


def call(*args):
    subprocess.run([adb, '-s', '1f25a7cf58fbe098', *args], check=True)


call('shell', 'mkdir -p ' + remote)
call('push', str(stage) + '/.', remote)
call('shell', f'cd {remote} && docker build --network none -t rk3588-meeting:1.1 .')
call('push', str(root / 'docker/portable/install.sh'), remote + '/install.sh')
call('push', str(root / 'docker/portable/configure-hotspot.sh'), remote + '/configure-hotspot.sh')
call('shell', f'bash -n {remote}/install.sh && bash -n {remote}/configure-hotspot.sh')
print('Portable image built and shell syntax checks passed', flush=True)
