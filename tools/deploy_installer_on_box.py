"""Finalize a verified APK atomically and enable the independent LAN installer."""
import hashlib
import json
from pathlib import Path
import subprocess
import time
import urllib.request

ROOT=Path('/home/sinz/meeting-download')
public=ROOT/'public'
release=json.loads((public/'release.json').read_text())
apk=public/'app.apk.part'
assert apk.is_file() and not apk.is_symlink()
assert apk.stat().st_size==release['bytes']
with apk.open('rb') as stream:
    assert hashlib.file_digest(stream,'sha256').hexdigest()==release['sha256']
for name in ['index.html','qr.png','release.json']:
    assert (public/name).is_file() and (public/name).stat().st_size>0
apk.replace(public/'app.apk')
for path in [ROOT/'server.py',*public.iterdir()]:
    path.chmod(0o644)
ROOT.chmod(0o755);public.chmod(0o755)
unit='rk3588-meeting-installer.service'
subprocess.run(['install','-m','644',str(ROOT/unit),'/etc/systemd/system/'+unit],check=True)
subprocess.run(['systemctl','daemon-reload'],check=True)
subprocess.run(['systemctl','enable',unit],check=True)
subprocess.run(['systemctl','restart',unit],check=True)
for _ in range(30):
    try:
        with urllib.request.urlopen('http://127.0.0.1:8093/health',timeout=2) as response:
            assert json.load(response)['status']=='ready'
        print(json.dumps({'status':'ready','url':release['pageUrl'],'release':release},ensure_ascii=False))
        break
    except OSError:
        time.sleep(1)
else:
    raise RuntimeError('Installer did not become ready')
