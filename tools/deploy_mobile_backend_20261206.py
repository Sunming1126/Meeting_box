"""Deliberate on-box upgrade: stopped old container retained, existing data/model mounts reused."""
import json
import os
import subprocess
import time
import urllib.request
from pathlib import Path
NAME='rk3588-meeting';BACKUP='rk3588-meeting-pre14-20261206'
ROOT=Path('/home/sinz/meeting-docker/offline-upgrade-20261206')
def command(*args,**kwargs):return subprocess.run(args,check=True,**kwargs)
def output(*args):return subprocess.check_output(args,text=True).strip()
assert os.geteuid()==0,'Run as root via the existing authorized USB management connection'
old=json.loads(output('docker','inspect',NAME))[0]
assert old['State']['Status']=='exited','Old service must be stopped before replacement'
assert not output('docker','ps','-q'),'Do not replace another running model'
assert not output('docker','ps','-aq','--filter','name=^'+BACKUP+'$'),'Backup name already exists; inspect rather than overwrite'
image=output('docker','image','inspect','rk3588-meeting:mobile-offline-qa','--format','{{.Id}}')
assert image.startswith('sha256:49db90a156c1'),'Use the exact image exercised by Android integration tests'
ROOT.mkdir(parents=True,exist_ok=True,mode=0o700)
previous=ROOT/'previous-container.json';previous.write_text(json.dumps(old,indent=2));previous.chmod(0o600)
unit='rk3588-meeting-mobile.service'
was_active=subprocess.run(['systemctl','is-active','--quiet',unit]).returncode==0
was_enabled=subprocess.run(['systemctl','is-enabled','--quiet',unit]).returncode==0
(ROOT/'previous-service.json').write_text(json.dumps(dict(active=was_active,enabled=was_enabled)))
renamed=False;created=False
try:
    if was_active:command('systemctl','stop',unit)
    if was_enabled:command('systemctl','disable',unit)
    command('docker','tag','rk3588-meeting:mobile-offline-qa','rk3588-meeting:1.4')
    command('docker','rename',NAME,BACKUP);renamed=True
    args=['docker','run','-d','--name',NAME,'--restart','unless-stopped','--network','host','--device','/dev/dri:/dev/dri','--security-opt','no-new-privileges:true','--log-opt','max-size=10m','--log-opt','max-file=3']
    for mount in old['Mounts']:
        assert mount['Type']=='bind'
        spec=f"type=bind,source={mount['Source']},target={mount['Destination']}"
        if not mount['RW']:spec+=',readonly'
        args+=['--mount',spec]
    for environment in old['Config']['Env']:args+=['--env',environment]
    args+=['rk3588-meeting:1.4']
    command(*args,stdout=subprocess.DEVNULL);created=True
    for attempt in range(120):
        try:
            with urllib.request.urlopen('http://127.0.0.1:8080/health',timeout=2) as r:llm=json.load(r)
            with urllib.request.urlopen('http://127.0.0.1:8091/health',timeout=2) as r:health=json.load(r)
            with urllib.request.urlopen('http://127.0.0.1:8091/api/capabilities',timeout=2) as r:capabilities=json.load(r)
            assert llm['model']=='qwen3.5-2b' and health['status']=='ready' and capabilities['phone_transcript_v2']
            receipt=dict(image=image,model=llm['model'],runtimeContext=llm.get('context'),health=health['status'],boxId=capabilities['boxId'],backupContainer=BACKUP,legacyHostGatewayDisabled=was_enabled,previousContainerWasStopped=True)
            (ROOT/'deployment.json').write_text(json.dumps(receipt,indent=2));print(json.dumps(receipt),flush=True)
            break
        except Exception:
            if attempt==119:raise
            if attempt%10==0:print('Waiting for retained 2B NPU and ASR startup...',flush=True)
            time.sleep(1)
except Exception:
    if created:
        subprocess.run(['docker','stop','-t','15',NAME],stdout=subprocess.DEVNULL)
        subprocess.run(['docker','rm',NAME],stdout=subprocess.DEVNULL)
    if renamed:command('docker','rename',BACKUP,NAME)
    if was_enabled:command('systemctl','enable',unit)
    if was_active:command('systemctl','start',unit)
    raise
