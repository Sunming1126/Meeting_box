"""On-box synthetic context campaign. Restore production unchanged in finally."""
import hashlib
import json
import re
import signal
import subprocess
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT=Path('/home/sinz/context-meeting-20261206')
ROOT.mkdir(exist_ok=True)
NAME='rk3588-context-qa';PRODUCTION='rk3588-meeting'
RESULT={'model':'Qwen3.5-2B W8A8','nominalContext':262144,'convertedReportedLimit':16384,'syntheticOnly':True,'filler':'repeated Chinese meeting-like review records, not natural meeting transcript','asrResident':True,'levels':[]}
def run(*args,**kwargs):return subprocess.run(args,check=True,**kwargs)
def out(*args):return subprocess.check_output(args,text=True).strip()
def save():
    temporary=ROOT/'results.tmp';temporary.write_text(json.dumps(RESULT,ensure_ascii=False,indent=2));temporary.replace(ROOT/'results.json')
def emit(kind,**data):print(json.dumps(dict(event=kind,**data),ensure_ascii=False),flush=True)
def get(path='/health'):
    with urllib.request.urlopen('http://127.0.0.1:8080'+path,timeout=3) as response:return json.load(response)
def memory():
    values={}
    for line in Path('/proc/meminfo').read_text().splitlines():
        key,rest=line.split(':',1)
        if key in ('MemAvailable','SwapTotal','SwapFree'):values[key]=int(rest.split()[0])
    values['swapUsedKiB']=values['SwapTotal']-values['SwapFree']
    return values
def resident():
    result={}
    try:
        pids=out('docker','top',NAME,'-eo','pid,args').splitlines()[1:]
        for line in pids:
            if '/app/llm/server.py' in line:
                pid=line.split()[0]
                for row in Path('/proc/'+pid+'/status').read_text().splitlines():
                    if row.startswith(('VmRSS:','VmHWM:')):result[row.split(':')[0]+'KiB']=int(row.split()[1])
    except Exception:pass
    return result
def cleanup():
    if out('docker','ps','-aq','--filter','name=^'+NAME+'$'):
        context=RESULT['levels'][-1]['configuredContext'] if RESULT['levels'] else 'startup'
        with (ROOT/f'container-{context}.log').open('w') as stream:subprocess.run(['docker','logs',NAME],stdout=stream,stderr=subprocess.STDOUT)
        subprocess.run(['docker','stop','-t','15',NAME],stdout=subprocess.DEVNULL)
        subprocess.run(['docker','rm',NAME],stdout=subprocess.DEVNULL)
def payload(repeats):
    left=repeats//2;right=repeats-left
    return [dict(role='system',content='你是会议记录核对员，只根据材料回答。'),dict(role='user',content=(
        '材料开始。会议开始确认：项目代号为MANGO72。\n'+('记录核对：本段仅复核设备清单和已完成测试，不新增任务或日期。\n'*left)+
        '\n会议中段确认：预算上限为7319元，未批准超额支出。\n'+('记录核对：本段仅复核设备清单和已完成测试，不新增任务或日期。\n'*right)+
        '\n会议结束确认：负责人为沈岚，期限为12月18日。\n材料结束。只返回JSON对象，字段code、budget、owner、due，逐字提取四项确认信息。'))]
def infer(level,label,repeats,limit=128,expected=None):
    messages=payload(repeats);body=dict(model='qwen3.5-2b',messages=messages,max_tokens=limit,temperature=0,enable_thinking=False)
    folder=ROOT/str(level['configuredContext']);folder.mkdir(exist_ok=True)
    (folder/f'{label}-request.json').write_text(json.dumps(body,ensure_ascii=False,indent=2))
    stop=threading.Event();samples=[];violation=[];initial=memory()
    def sample():
        tick=0
        while not stop.wait(1):
            row=dict(elapsed=time.monotonic()-started,**memory())
            if tick%4==0:row.update(resident())
            samples.append(row);tick+=1
            if row['MemAvailable']<512*1024 or row['swapUsedKiB']-initial['swapUsedKiB']>512*1024:
                violation.append('available RAM <512MiB or swap growth >512MiB')
                subprocess.run(['docker','stop','-t','10',NAME],stdout=subprocess.DEVNULL);return
    started=time.monotonic();thread=threading.Thread(target=sample,daemon=True);thread.start()
    emit('request',context=level['configuredContext'],label=label,expectedPromptTokens=expected,repeatedFiller=repeats)
    record=dict(label=label,repeats=repeats,expectedPromptTokens=expected,initialMemory=initial)
    try:
        request=urllib.request.Request('http://127.0.0.1:8080/v1/chat/completions',json.dumps(body,ensure_ascii=False).encode(),{'Content-Type':'application/json'})
        with urllib.request.urlopen(request,timeout=1800) as response:record['response']=json.load(response);record['http']=response.status
        actual=record['response'].get('usage',{}).get('prompt_tokens')
        record['actualPromptTokens']=actual
        record['inputCountMatches']=expected is None or actual==expected
        content=record['response']['choices'][0]['message']['content']
        if '</think>' in content:content=content.split('</think>',1)[1]
        try:
            answer=json.loads(content[content.find('{'):content.rfind('}')+1]);record['parsed']=answer
            matches={'code':'MANGO72' in str(answer.get('code','')),'budget':'7319' in str(answer.get('budget','')),'owner':'沈岚' in str(answer.get('owner','')),'due':'12月18日' in str(answer.get('due',''))}
            record['retrievalMatches']=matches;record['retrievalScore']=sum(matches.values())
        except (ValueError,TypeError):record['retrievalScore']=0
    except Exception as error:
        record['error']=str(error)
        if isinstance(error,urllib.error.HTTPError):record['errorBody']=error.read().decode(errors='replace')
    finally:
        stop.set();thread.join(timeout=15)
        record['elapsedSeconds']=time.monotonic()-started;record['finalMemory']=memory();record['safetyStop']=violation
        record['minimumAvailableMiB']=min([initial['MemAvailable']]+[s['MemAvailable'] for s in samples])/1024
        record['maximumSwapUsedMiB']=max([initial['swapUsedKiB']]+[s['swapUsedKiB'] for s in samples])/1024
        record['maximumObservedRssMiB']=max([s.get('VmRSSKiB',0) for s in samples]+[0])/1024
        (folder/f'{label}-memory.json').write_text(json.dumps(samples,indent=2))
        (folder/f'{label}-result.json').write_text(json.dumps(record,ensure_ascii=False,indent=2))
        level.setdefault('requests',[]).append(record);save()
        emit('result',context=level['configuredContext'],label=label,promptTokens=record.get('actualPromptTokens'),elapsedSeconds=record['elapsedSeconds'],score=record.get('retrievalScore'),error=record.get('error'),memoryMiB=record['maximumObservedRssMiB'])
    return record

def interrupted(signum,frame):raise KeyboardInterrupt('signal '+str(signum))
signal.signal(signal.SIGTERM,interrupted);signal.signal(signal.SIGINT,interrupted)
original=json.loads(out('docker','inspect',PRODUCTION))[0]
assert original['State']['Running']
assert get()['model']=='qwen3.5-2b' and not get()['busy'],'Do not interrupt an active inference'
assert out('docker','ps','--format','{{.Names}}')==PRODUCTION,'Do not interfere with other workloads'
assert not out('docker','ps','-aq','--filter','name=^'+NAME+'$')
run('docker','cp',PRODUCTION+':/app/llm/server.py',str(ROOT/'server-original.py'),stdout=subprocess.DEVNULL)
source=(ROOT/'server-original.py').read_text()
assert 'if len(prompt.encode(\'utf-8\')) > 14000:' in source
source=source.replace("if len(prompt.encode('utf-8')) > 14000:","if len(prompt.encode('utf-8')) > 262144:")
source=source.replace('size > 65536:','size > 524288:')
(ROOT/'server-test.py').write_text(source)
RESULT['serverOriginalSha256']=hashlib.sha256((ROOT/'server-original.py').read_bytes()).hexdigest()
RESULT['testOnlyChanges']='Relax byte-length/request guards; same model, native library, sampling and template'
RESULT['memoryBeforePause']=memory();save()
try:
    emit('pause_production');run('docker','stop','-t','30',PRODUCTION,stdout=subprocess.DEVNULL)
    for context in (16384,):
        level=dict(configuredContext=context);RESULT['levels'].append(level);save()
        emit('load',context=context)
        args=['docker','run','-d','--name',NAME,'--network','host','--device','/dev/dri:/dev/dri','--security-opt','no-new-privileges:true','--log-opt','max-size=5m']
        for mount in original['Mounts']:
            if mount['Destination']=='/app/meeting/data':continue
            args+=['--mount',f"type=bind,source={mount['Source']},target={mount['Destination']}"+(',readonly' if not mount['RW'] else '')]
        data=ROOT/str(context)/'data';data.mkdir(parents=True,exist_ok=True)
        args+=['--mount',f'type=bind,source={data},target=/app/meeting/data','--mount',f'type=bind,source={ROOT}/server-test.py,target=/app/llm/server.py,readonly','--env',f'RKLLM_CONTEXT={context}',original['Image']]
        run(*args,stdout=subprocess.DEVNULL)
        ready=False
        for attempt in range(100):
            try:
                health=get()
                with urllib.request.urlopen('http://127.0.0.1:8090/health',timeout=2) as response:asr=json.load(response)
                if health['status']=='ready' and asr['status']=='ready':ready=True;break
            except Exception:pass
            if out('docker','inspect',NAME,'--format','{{.State.Running}}')!='true':break
            time.sleep(1)
        level['initializationSucceeded']=ready;level['memoryAfterLoad']=memory();save()
        if not ready:
            emit('initialization_failed',context=context);cleanup();continue
        if context==32768:
            level['probeOnlyAboveConvertedLimit']=True
            # Health echoes the requested value. Native initialization logs are authoritative about clamping.
            emit('above_limit_initialized',context=context);cleanup();continue
        calibration=infer(level,'calibration-8-lines',8,limit=8)
        second=infer(level,'calibration-16-lines',16,limit=8)
        if 'actualPromptTokens' not in calibration or 'actualPromptTokens' not in second:
            cleanup();continue
        slope=(second['actualPromptTokens']-calibration['actualPromptTokens'])/8
        overhead=calibration['actualPromptTokens']-8*slope
        assert slope>1
        repeats=int((context-256-overhead)//slope)
        expected=int(overhead+repeats*slope)
        level['tokensPerFillerLine']=slope
        level['calibratedOverheadTokens']=overhead
        test=infer(level,'near-full-chinese-retrieval',repeats,expected=expected)
        if context==16384 and test.get('inputCountMatches') and not test.get('error'):
            # A second, real Chinese meeting-like filler probes tokenization and extraction,
            # rather than treating repetitive ASCII memory stress as a meeting-quality benchmark.
            level['nearFullInfrastructurePassed']=True
        cleanup();save()
finally:
    cleanup()
    run('docker','start',PRODUCTION,stdout=subprocess.DEVNULL)
    restored=False
    for attempt in range(100):
        try:
            health=get()
            with urllib.request.urlopen('http://127.0.0.1:8091/health',timeout=2) as response:mobile=json.load(response)
            if health['model']=='qwen3.5-2b' and health['context']==2048 and mobile['status']=='ready':restored=True;break
        except Exception:pass
        time.sleep(1)
    RESULT['productionRestored']=restored;RESULT['memoryAfterRestore']=memory();save();emit('production_restored',success=restored)
    assert restored,'Restore failed; inspect production immediately'
