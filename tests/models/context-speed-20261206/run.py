"""On-box matched-input 4K/16K benchmark, three rounds, production restored in finally."""
import shutil

# Reuse the already exercised isolation, sampling and inference code, without running its campaign.
from pathlib import Path
helper=Path(__file__).with_name('context-harness.py').read_text()
exec(compile(helper.split('original=json.loads',1)[0],'context-harness-definitions','exec'))
ROOT=Path('/home/sinz/context-speed-20261206');ROOT.mkdir(exist_ok=True)
NAME='rk3588-context-speed-qa'
RESULT=dict(model='Qwen3.5-2B W8A8',nominalContext=262144,convertedReportedLimit=16384,
            contexts=[4096,16384],rounds=3,syntheticOnly=True,asrResidentIdle=True,
            method='same Chinese synthetic input bytes and temperature0/max_tokens64; clear KV each request; warmup per block; AB/BA/AB block order',levels=[])
base_memory=memory
def memory():
    result=base_memory()
    for key,path in [('temperatureMilliC','/sys/class/thermal/thermal_zone0/temp'),('cpu4KHz','/sys/devices/system/cpu/cpu4/cpufreq/scaling_cur_freq')]:
        try:result[key]=int(Path(path).read_text().strip())
        except (OSError,ValueError):pass
    return result

def payload(repeats):
    left=repeats//2;right=repeats-left
    filler='记录核对：本段仅复核设备清单和已完成测试，不新增任务或日期。\n'
    return [dict(role='system',content='你是会议记录核对员，只根据材料回答。'),dict(role='user',content=(
        '材料开始。会议开始确认：项目代号为MANGO72。\n'+filler*left+
        '\n会议中段确认：预算上限为7319元，未批准超额支出。\n'+filler*right+
        '\n会议结束确认：负责人为沈岚，期限为12月18日。\n材料结束。只返回JSON对象，字段code、budget、owner、due，逐字提取四项确认信息。'))]

original=json.loads(out('docker','inspect',PRODUCTION))[0]
assert original['State']['Running'] and get()['context']==2048 and not get()['busy']
assert out('docker','ps','--format','{{.Names}}')==PRODUCTION
assert not out('docker','ps','-aq','--filter','name=^'+NAME+'$')
assert not (ROOT/'results.json').exists(),'Do not overwrite completed or partial measurements'
run('docker','cp',PRODUCTION+':/app/llm/server.py',str(ROOT/'server-original.py'),stdout=subprocess.DEVNULL)
source=(ROOT/'server-original.py').read_text()
source=source.replace("if len(prompt.encode('utf-8')) > 14000:","if len(prompt.encode('utf-8')) > 262144:")
source=source.replace('size > 65536:','size > 524288:')
(ROOT/'server-test.py').write_text(source)
RESULT['serverOriginalSha256']=hashlib.sha256((ROOT/'server-original.py').read_bytes()).hexdigest()
RESULT['testOnlyChanges']='relax HTTP byte caps in test copy only'
save()
try:
    emit('pause_production');run('docker','stop','-t','30',PRODUCTION,stdout=subprocess.DEVNULL)
    schedule=[(1,4096),(1,16384),(2,16384),(2,4096),(3,4096),(3,16384)]
    orders={1:[1024,2048,3072,3968],2:[3968,3072,2048,1024],3:[2048,3968,1024,3072]}
    for block,(round_id,context) in enumerate(schedule,1):
        level=dict(configuredContext=context,round=round_id,block=block);RESULT['levels'].append(level);save()
        emit('load',context=context,round=round_id,block=block)
        args=['docker','run','-d','--name',NAME,'--network','host','--device','/dev/dri:/dev/dri','--security-opt','no-new-privileges:true','--log-opt','max-size=5m']
        for mount in original['Mounts']:
            if mount['Destination']=='/app/meeting/data':continue
            args+=['--mount',f"type=bind,source={mount['Source']},target={mount['Destination']}"+(',readonly' if not mount['RW'] else '')]
        data=ROOT/'data'/str(block);data.mkdir(parents=True,exist_ok=True)
        args+=['--mount',f'type=bind,source={data},target=/app/meeting/data','--mount',f'type=bind,source={ROOT}/server-test.py,target=/app/llm/server.py,readonly','--env',f'RKLLM_CONTEXT={context}',original['Image']]
        run(*args,stdout=subprocess.DEVNULL)
        ready=False
        for attempt in range(100):
            try:
                health=get()
                with urllib.request.urlopen('http://127.0.0.1:8090/health',timeout=2) as response:asr=json.load(response)
                if health['context']==context and asr['status']=='ready':ready=True;break
            except Exception:pass
            if out('docker','inspect',NAME,'--format','{{.State.Running}}')!='true':break
            time.sleep(1)
        assert ready,'test service did not initialize'
        warmup=infer(level,f'round-{round_id}-warmup',8,limit=8,expected=267)
        assert warmup.get('actualPromptTokens')==267
        if block==1:
            calibration=infer(level,'token-calibration-16-lines',16,limit=8,expected=427)
            assert calibration.get('actualPromptTokens')==427
        for target in orders[round_id]:
            repeats=(target-107)//20
            expected=107+20*repeats
            record=infer(level,f'round-{round_id}-input-{target}',repeats,limit=64,expected=expected)
            record['nominalInputBucket']=target
            record['requestSha256']=hashlib.sha256(json.dumps(dict(messages=payload(repeats),max_tokens=64,temperature=0,enable_thinking=False),ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
            assert record.get('inputCountMatches') and record.get('http')==200 and not record['safetyStop'],record.get('error','input truncated or safety stop')
            usage=record['response']['usage'];assert usage['total_tokens']<=context
            assert record['response']['choices'][0]['finish_reason']=='stop' and usage['completion_tokens']<63
            save()
        cleanup()
        shutil.copyfile(ROOT/f'container-{context}.log',ROOT/f'container-block-{block}-{context}.log')
        save()
finally:
    cleanup();run('docker','start',PRODUCTION,stdout=subprocess.DEVNULL)
    restored=False
    for attempt in range(100):
        try:
            health=get()
            with urllib.request.urlopen('http://127.0.0.1:8091/health',timeout=2) as response:mobile=json.load(response)
            if health['model']=='qwen3.5-2b' and health['context']==2048 and mobile['status']=='ready':restored=True;break
        except Exception:pass
        time.sleep(1)
    RESULT['productionRestored']=restored;save();emit('production_restored',success=restored)
    assert restored
