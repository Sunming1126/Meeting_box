"""Briefly quiesce the existing gateway and archive existing meeting data privately on-box."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
os.umask(0o077)
root=Path('/home/sinz/meeting-docker/offline-upgrade-20261206')
root.mkdir(parents=True,exist_ok=True,mode=0o700)
target=root/'data-before-v14.tar.gz'
assert not target.exists(),'Do not overwrite an existing backup'
assert shutil.disk_usage(root).free>512*1024*1024+120*1024*1024
unit='rk3588-meeting-mobile.service'
active=subprocess.run(['systemctl','is-active','--quiet',unit]).returncode==0
try:
    if active:subprocess.run(['systemctl','stop',unit],check=True)
    temporary=target.with_suffix('.gz.partial')
    subprocess.run(['tar','-C','/home/sinz/meeting-app','-czf',str(temporary),'data'],check=True)
    temporary.rename(target)
finally:
    if active:subprocess.run(['systemctl','start',unit],check=True)
with target.open('rb') as stream:digest=hashlib.file_digest(stream,'sha256').hexdigest()
print(f'Backup bytes={target.stat().st_size} SHA256={digest}',flush=True)
