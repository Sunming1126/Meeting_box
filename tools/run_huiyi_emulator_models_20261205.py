"""Drive the real HuiYi Android UI against each box model; capture raw and parsed notes."""
import argparse
import json
import subprocess
import time
import urllib.request
from pathlib import Path
from huiyi_android_ui_20261205 import click,nodes,screenshot,ADB

ROOT=Path(__file__).resolve().parents[1]
E=ROOT/'tests/huiyi'
PKG='io.github.lingyichen.huiyi'
DATA='/data/user/0/'+PKG
MODELS=[('qwen08','qwen3.5-0.8b'),('qwen2b','qwen3.5-2b'),('qwen317b','qwen3-1.7b'),('qwen253b','qwen2.5-3b-instruct'),('deepseek15','deepseek-r1-distill-qwen-1.5b')]

def adb(*args,**kw):return subprocess.run(ADB+list(args),check=True,**kw)
def read_remote(path):
    return subprocess.check_output(ADB+['exec-out','cat',path]).decode('utf-8')
def control(path,data):
    req=urllib.request.Request('http://127.0.0.1:18194'+path,json.dumps(data).encode(),{'Content-Type':'application/json'})
    with urllib.request.urlopen(req,timeout=240) as r:return json.load(r)
def health():
    with urllib.request.urlopen('http://127.0.0.1:18180/health',timeout=3) as r:return json.load(r)
def idle(timeout=600):
    end=time.monotonic()+timeout
    while time.monotonic()<end:
        try:
            if not health()['busy']:return
        except Exception:pass
        time.sleep(2)
    raise TimeoutError('Backend did not become idle')
def save(path,data):
    tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8');tmp.replace(path)
def label(model,case,sid=None):save(E/'active-case.json',{'phase':'huiyi-default','model':model,'case':case,'session':sid})

def configure(model,name):
    label(model,'startup')
    adb('shell','am','force-stop',PKG,stdout=subprocess.DEVNULL)
    settings=json.loads(read_remote(DATA+'/files/HuiYi/settings.json'))
    provider=next(p for p in settings['providers'] if p['id']=='rkbox-local')
    provider['model']=name
    local=E/'settings-next.json';save(local,settings)
    adb('push',str(local),'/data/local/tmp/huiyi-settings-next.json',stdout=subprocess.DEVNULL)
    uid=read_remote('/proc/self/status') if False else subprocess.check_output(ADB+['shell','stat','-c','%u',DATA],text=True).strip()
    assert uid.isdigit()
    adb('shell','cp','/data/local/tmp/huiyi-settings-next.json',DATA+'/files/HuiYi/settings.json')
    adb('shell','chown',uid+':'+uid,DATA+'/files/HuiYi/settings.json')
    adb('shell','am','start','-n',PKG+'/'+PKG+'.MainActivity',stdout=subprocess.DEVNULL)
    time.sleep(2)
    idle()

def one(model,case):
    sid=f'huiyi-repro-{model}-{case}'
    path=DATA+'/files/HuiYi/Sessions/'+sid+'/session.json'
    idle();label(model,case,sid)
    before=json.loads(read_remote(path))
    assert not before.get('notes'),'This runner does not overwrite an already tested meeting'
    log_before=read_remote(DATA+'/no_backup/HuiYi/debug.log')
    adb('shell','am','start','-n',PKG+'/'+PKG+'.UI.SessionDetailActivity','--es','session_id',sid,'--ez','prefer_notes','true',stdout=subprocess.DEVNULL)
    time.sleep(.7)
    started=time.monotonic();click(rid='detailGenerateBtn')
    status='timeout';session=None;new_log=''
    while time.monotonic()-started<420:
        try:
            session=json.loads(read_remote(path))
            if session.get('notes',{}).get('final'):
                status='displayed';break
        except Exception:pass
        try:
            full_log=read_remote(DATA+'/no_backup/HuiYi/debug.log')
            new_log=full_log[len(log_before):]
            if 'notes: update failed' in new_log or 'notes: no usable reply' in new_log:
                status='client_failed';break
        except Exception:pass
        time.sleep(2)
    ui_seconds=time.monotonic()-started
    # A client timeout must not race the following model/request: let the isolated
    # backend finish and save its raw response, then record both outcomes.
    idle()
    time.sleep(.5)
    full_log=read_remote(DATA+'/no_backup/HuiYi/debug.log');new_log=full_log[len(log_before):]
    session=json.loads(read_remote(path))
    click(rid='detailTabNotes')
    texts=[n.attrib.get('text') for n in nodes() if n.attrib.get('text')]
    screenshot(model+'-'+case)
    request_files=[]
    for f in sorted((E/'requests').glob('*.json')):
        r=json.loads(f.read_text(encoding='utf-8'))
        if r.get('label',{}).get('model')==model and r.get('label',{}).get('case')==case:
            request_files.append(f.name)
    result={'model':model,'case':case,'session_id':sid,'context':4096,'client_status':status,'ui_seconds':ui_seconds,'session':session,'ui_text':texts,'client_log':new_log,'request_files':request_files,'app':'HuiYi original v0.6.4 source build','template':'general','temperature':.2}
    folder=E/'results'/model;folder.mkdir(parents=True,exist_ok=True);save(folder/(case+'.json'),result)
    print(json.dumps({'model':model,'case':case,'status':status,'ui_seconds':round(ui_seconds,2),'requests':len(request_files),'has_notes':bool(session.get('notes'))},ensure_ascii=False),flush=True)
    return {k:result[k] for k in ['model','case','client_status','ui_seconds','request_files']}

def main():
    p=argparse.ArgumentParser();p.add_argument('--only');p.add_argument('--cases',nargs='+',default=['c1','c2','asr']);a=p.parse_args()
    models=[m for m in MODELS if not a.only or m[0]==a.only]
    assert models
    progress={'completed':0,'total':len(models)*len(a.cases),'results':[],'errors':{}}
    save(E/'progress.json',progress)
    try:
        for model,name in models:
            result_dir=E/'results'/model
            if all((result_dir/(c+'.json')).exists() for c in a.cases):continue
            state=control('/load',{'model':model});save(E/(model+'-load.json'),state)
            configure(model,name)
            for case in a.cases:
                if (result_dir/(case+'.json')).exists():continue
                progress['active']={'model':model,'case':case};save(E/'progress.json',progress)
                print('START '+model+' '+case,flush=True)
                summary=one(model,case);progress['completed']+=1;progress['results'].append(summary);save(E/'progress.json',progress)
        progress['finished']=True;progress.pop('active',None)
    except Exception as e:
        progress['errors']['runner']=str(e);raise
    finally:
        control('/stop',{});save(E/'progress.json',progress)
        print('Stopped isolated model; production unchanged',flush=True)

if __name__=='__main__':main()
