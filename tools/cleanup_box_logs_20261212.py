"""User-authorized old system-log cleanup, no backup, preserve recent records."""
import json
from pathlib import Path
import shutil
import subprocess

def run(*args):
    return subprocess.run(args,check=True,text=True,capture_output=True).stdout

before=shutil.disk_usage('/')
out={'before_free_bytes':before.free,'journal_before':run('journalctl','--disk-usage')}
config=Path('/etc/systemd/journald.conf.d/meeting-size-limit.conf')
config.parent.mkdir(exist_ok=True)
config.write_text('[Journal]\nSystemMaxUse=256M\nSystemKeepFree=2G\nRuntimeMaxUse=64M\n')
out['rotate']=run('journalctl','--rotate')
out['vacuum']=run('journalctl','--vacuum-size=256M')
run('systemctl','restart','systemd-journald')
syslog=Path('/var/log/syslog')
assert syslog.resolve()==syslog and syslog.is_file()
out['syslog_before_bytes']=syslog.stat().st_size
run('systemctl','stop','rsyslog')
try:
    with syslog.open('r+b') as f:
        size=f.seek(0,2)
        f.seek(max(0,size-20*1024**2))
        tail=f.read()
        if size>len(tail):
            tail=tail.split(b'\n',1)[-1]
        f.seek(0);f.write(tail);f.truncate()
finally:
    run('systemctl','start','rsyslog')
rotate=Path('/etc/logrotate.d/rsyslog')
text=rotate.read_text()
assert '\tweekly' in text and '\trotate 4' in text
rotate.write_text(text.replace('\tweekly','\tdaily\n\tmaxsize 20M').replace('\trotate 4','\trotate 3'))
out.update(journal_after=run('journalctl','--disk-usage'),syslog_after_bytes=syslog.stat().st_size,
           after_free_bytes=shutil.disk_usage('/').free,rsyslog=run('systemctl','is-active','rsyslog'),
           journald=run('systemctl','is-active','systemd-journald'))
out['freed_bytes']=out['after_free_bytes']-out['before_free_bytes']
Path('/home/sinz/meeting-log-cleanup-20261212.json').write_text(json.dumps(out,ensure_ascii=False,indent=2))
print(json.dumps(out,ensure_ascii=False,indent=2))
