"""Collect immutable result JSONs over ADB; no box mutations."""
import argparse
import json
import subprocess
from pathlib import Path

p=argparse.ArgumentParser();p.add_argument('--phase',default='matrix');p.add_argument('--show-new',action='store_true');a=p.parse_args()
root=Path(__file__).resolve().parents[1]/'tests/models/prompt-matrix-20261205'
box='/home/sinz/prompt-matrix-20261205'
adb=['adb','-s','1f25a7cf58fbe098']
r=subprocess.run(adb+['shell','cat',box+'/progress-'+a.phase+'.json'],check=True,stdout=subprocess.PIPE)
progress=json.loads(r.stdout.decode('utf-8'))
(root/('progress-'+a.phase+'.json')).write_text(json.dumps(progress,ensure_ascii=False,indent=2),encoding='utf-8')
for item in progress['results']:
    local=root/item['file']
    if local.exists():continue
    local.parent.mkdir(exist_ok=True)
    subprocess.run(adb+['pull',box+'/'+item['file'],str(local)],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    if a.show_new:
        result=json.loads(local.read_text(encoding='utf-8'))
        print(json.dumps({'file':item['file'],'usage':result.get('usage'),'metrics':result.get('metrics'),'auto':{k:v for k,v in result.get('automatic_checks',{}).items() if k!='parsed'},'answer':result.get('final_text'),'error':result.get('error')},ensure_ascii=False))
print(json.dumps({'completed':progress['completed'],'total':progress['total'],'finished':progress.get('finished',False),'active':progress.get('active'),'errors':progress['model_errors']},ensure_ascii=False))
