"""On-box, reversible replacement of the authorized service configuration with 16K."""
import json
import os
import subprocess
import time
import urllib.request
from pathlib import Path
os.umask(0o077)
ROOT=Path('/home/sinz/meeting-docker/context16k-20261206');ROOT.mkdir(parents=True,exist_ok=True)
NAME='rk3588-meeting';BACKUP='rk3588-meeting-pre16k-20261206';IMAGE='rk3588-meeting:1.4-16k'
def out(*args):return subprocess.check_output(args,text=True).strip()
def run(*args):subprocess.run(args,check=True,stdout=subprocess.DEVNULL)
def get(port,path='/health'):
    with urllib.request.urlopen(f'http://127.0.0.1:{port}'+path,timeout=4) as response:return json.load(response)
old=json.loads(out('docker','inspect',NAME))[0]
assert old['State']['Running']
assert out('docker','ps','--format','{{.Names}}')==NAME
assert not out('docker','ps','-aq','--filter','name=^'+BACKUP+'$')
assert not get(8080)['busy'],'Please wait for the active inference to finish before replacing'
box_id=get(8091,'/api/capabilities')['boxId']
(ROOT/'previous-container.json').write_text(json.dumps(old,indent=2))
renamed=False;created=False
try:
    run('docker','stop','-t','30',NAME)
    run('docker','rename',NAME,BACKUP);renamed=True
    args=['docker','run','-d','--name',NAME,'--restart','unless-stopped','--network','host','--device','/dev/dri:/dev/dri','--security-opt','no-new-privileges:true','--log-opt','max-size=10m','--log-opt','max-file=3']
    for mount in old['Mounts']:
        assert mount['Type']=='bind'
        args+=['--mount',f"type=bind,source={mount['Source']},target={mount['Destination']}"+(',readonly' if not mount['RW'] else '')]
    for value in old['Config']['Env']:
        if not value.startswith('RKLLM_CONTEXT='):args+=['--env',value]
    args+=['--env','RKLLM_CONTEXT=16384',IMAGE]
    result=subprocess.run(args,capture_output=True,text=True)
    if result.returncode:
        (ROOT/'docker-run-error.log').write_text(result.stderr)
        raise RuntimeError('Docker创建失败，已将错误保存到盒子私有部署目录')
    created=True
    for attempt in range(120):
        try:
            llm=get(8080);mobile=get(8091);cap=get(8091,'/api/capabilities')
            assert llm['model']=='qwen3.5-2b' and llm['context']==16384
            assert mobile['status']=='ready' and cap['boxId']==box_id
            receipt=dict(image=out('docker','inspect',NAME,'--format','{{.Image}}'),tag=IMAGE,context=llm['context'],model=llm['model'],boxId=box_id,health=mobile['status'],backupContainer=BACKUP,dataAndIdentityPreserved=True)
            run('docker','update','--restart=no',BACKUP)
            (ROOT/'deployment.json').write_text(json.dumps(receipt,indent=2));print(json.dumps(receipt),flush=True)
            break
        except Exception:
            if attempt==119:raise
            if attempt%10==0:print('Waiting for 16K model and existing ASR...',flush=True)
            time.sleep(1)
except BaseException:
    if created:
        subprocess.run(['docker','stop','-t','15',NAME],stdout=subprocess.DEVNULL)
        subprocess.run(['docker','rm',NAME],stdout=subprocess.DEVNULL)
    if renamed:
        run('docker','rename',BACKUP,NAME)
        run('docker','update','--restart='+old['HostConfig']['RestartPolicy']['Name'],NAME)
    run('docker','start',NAME)
    raise
