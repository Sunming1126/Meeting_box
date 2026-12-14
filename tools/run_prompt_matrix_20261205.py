"""Box-only isolated NPU prompt matrix; never changes production or model files."""
import argparse
import ast
import hashlib
import json
import shutil
import subprocess
import threading
import time
import urllib.request
import wave
from pathlib import Path
from compare_qwen35_20261202 import CASES, memory
from prompt_matrix_spec_20261205 import STRICT, EXAMPLES, VALIDATION, CRITERIA

ROOT = Path('/home/sinz/prompt-matrix-20261205')
NAME = 'rk3588-prompt-matrix'
CONTEXT = 4096
MODELS = [
    dict(id='qwen08', name='qwen3.5-0.8b', path='/home/sinz/model-comparison-20261204/models/qwen3.5-0.8b_w8a8_rk3588.rkllm', sha='ba85edac97e8f4ed2cdf0d94a3744b5609385b4706c45677f55cdaeb465ce054', native=262144),
    dict(id='qwen2b', name='qwen3.5-2b', path='/home/sinz/rkllm-qwen35/models/qwen3.5-2b_w8a8_rk3588.rkllm', sha='db51bb3bf432441c9efa21c34d5431a8b32c8d7eea59d28d5ebeef71c65b18ff', native=262144),
    dict(id='qwen317b', name='qwen3-1.7b', path='/home/sinz/qwen25-qwen3-test-20261205/models/Qwen3-1.7B_RK3588_w8a8.rkllm', sha='384294b54bf68b61590c4d818c33e27d67dbeced51fb9f1f93014f0ad06d2545', native=32768),
    dict(id='qwen253b', name='qwen2.5-3b-instruct', path='/home/sinz/qwen25-qwen3-test-20261205/models/Qwen2.5-3B-Instruct_RK3588_w8a8.rkllm', sha='054a4ac54ea7d483ac17431df5286eb6b2a81d351fbb44b55dc4491f71a7ea46', native=32768),
    dict(id='deepseek15', name='deepseek-r1-distill-qwen-1.5b', path='/home/sinz/model-comparison-20261204/models/DeepSeek-R1-Distill-Qwen-1.5B_RK3588_w8a8.rkllm', sha='d00038d619c1905ac66ab5d499019d80889d37cc1f81be491cc503e284950c2d', native=131072),
]

def save(path, value):
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2))
    tmp.replace(path)

def run(*a, **kw):
    return subprocess.run(a, check=True, text=True, **kw)

def get(port):
    with urllib.request.urlopen(f'http://127.0.0.1:{port}/health', timeout=3) as r:
        return json.load(r)

def ready(port):
    for _ in range(120):
        try:
            return get(port)
        except Exception:
            if subprocess.check_output(['docker','inspect','-f','{{.State.Running}}',NAME],text=True).strip() != 'true':
                raise RuntimeError('Isolated test container exited')
            time.sleep(1)
    raise TimeoutError('Initialization timed out')

def check_json(text, transcript):
    value = text.strip()
    if value.startswith('```'):
        value = value.split('\n',1)[-1].rsplit('```',1)[0].strip()
    result = {'json_valid': False, 'schema_valid': False, 'quote_errors': []}
    try:
        def unique_keys(pairs):
            data={}
            for key,value in pairs:
                if key in data:
                    raise ValueError('Duplicate JSON key: '+key)
                data[key]=value
            return data
        data=json.loads(value,object_pairs_hook=unique_keys)
        result['json_valid']=True
        assert isinstance(data,dict) and set(data)=={'摘要','已确认决议','待办','未决问题'}
        assert isinstance(data['摘要'],str)
        assert all(isinstance(data[k],list) for k in ['已确认决议','待办','未决问题'])
        assert all(isinstance(x,str) for x in data['未决问题'])
        for category,keys in [('已确认决议',{'事项','依据'}),('待办',{'任务','负责人','期限','依据'})]:
            for i,item in enumerate(data[category]):
                assert isinstance(item,dict) and set(item)==keys
                assert all(isinstance(item[k],str) and item[k] for k in keys)
                if item['依据'] not in transcript:
                    result['quote_errors'].append({'category':category,'index':i,'quote':item['依据']})
        result['schema_valid']=True
        result['parsed']=data
    except Exception as e:
        result['parse_error']=str(e)
    return result

def generate(model, variant, temperature, title, transcript, phase, repeat):
    instruction=STRICT+(EXAMPLES if variant=='fewshot' else '')
    user='<本次会议>\n'+transcript+'\n</本次会议>'
    reasoning=model['id']=='deepseek15'
    budget=1536 if reasoning else 600
    payload={'messages':[{'role':'system','content':instruction},{'role':'user','content':user}], 'temperature':temperature,'max_tokens':budget,'enable_thinking':reasoning,'stream':True}
    item={'model':model['id'],'variant':variant,'temperature':temperature,'phase':phase,'repeat':repeat,'case':title,'transcript':transcript,'context':CONTEXT,'budget':budget,'reasoning':reasoning,'memory_before':memory()}
    started=time.monotonic()
    stop=threading.Event(); samples=[]
    def monitor():
        while not stop.is_set():
            samples.append(memory());stop.wait(.25)
    thread=threading.Thread(target=monitor);thread.start()
    raw=''; first=None; final={}; done=False
    try:
        request=urllib.request.Request('http://127.0.0.1:8180/v1/chat/completions',json.dumps(payload).encode(),{'Content-Type':'application/json'})
        with urllib.request.urlopen(request,timeout=600) as response:
            for line in response:
                if time.monotonic()-started>600:
                    raise TimeoutError('600-second generation limit')
                if not line.startswith(b'data: '):continue
                value=line[6:].decode().strip()
                if value=='[DONE]':done=True;break
                event=json.loads(value)
                if 'error' in event:raise RuntimeError(str(event['error']))
                choice=event['choices'][0];raw+=choice['delta'].get('content','')
                visible=raw.split('</think>',1)[1] if reasoning and '</think>' in raw else ('' if reasoning else raw)
                if visible.strip() and first is None:first=time.monotonic()-started
                if choice.get('finish_reason'):final=event
        assert done and final,'Incomplete SSE stream'
        answer=raw.split('</think>',1)[1] if reasoning and '</think>' in raw else ('' if reasoning else raw)
        for token in ['<｜end▁of▁sentence｜>','<|im_end|>','<|endoftext|>']:answer=answer.replace(token,'')
        item.update(raw_text=raw,final_text=answer.strip(),first_final_s=first,usage=final.get('usage',{}),metrics=final.get('metrics',{}),finish_reason=final['choices'][0]['finish_reason'])
        item['near_limit']=item['usage'].get('completion_tokens',0)>=budget-1
        item['within_context_budget']=item['usage'].get('prompt_tokens',0)+budget<=CONTEXT
        item['automatic_checks']=check_json(answer,transcript)
    except Exception as error:
        item.update(error=str(error),raw_text=raw)
    finally:
        stop.set();thread.join()
        item['wall_seconds']=time.monotonic()-started
        item['memory_after']=memory()
        item['minimum_available_kib']=min((s['MemAvailable'] for s in samples),default=0)
        item['minimum_swap_free_kib']=min((s['SwapFree'] for s in samples),default=0)
    return item

def prepare(model):
    folder=ROOT/model['id'];folder.mkdir(exist_ok=True);(folder/'data').mkdir(exist_ok=True)
    path=Path(model['path'])
    with path.open('rb') as f:assert hashlib.file_digest(f,'sha256').hexdigest()==model['sha']
    source=(ROOT/'server-base.py').read_text()
    assert "MODEL_NAME = 'qwen3.5-2b'" in source
    source=source.replace("MODEL_NAME = 'qwen3.5-2b'",'MODEL_NAME = '+repr(model['name'])).replace('models/qwen3.5-2b_w8a8_rk3588.rkllm','models/'+path.name)
    source=source.replace('READY: Qwen3.5-2B','READY: '+model['name'])
    source=source.replace('if not 1 <= limit <= 1024:','if not 1 <= limit <= 1536:')
    if model['id']=='qwen253b':
        suffix=r"    prompt += '<think>\n' if thinking else '<think>\n\n</think>\n\n'"
        assert suffix in source;source=source.replace(suffix,'    # Qwen2.5 standard ChatML; no thinking prefix.')
    if model['id']=='deepseek15':
        a,b=source.index('def format_messages('),source.index('def initialize(')
        source=source[:a]+'''def format_messages(messages, thinking=True):
    text = '\\n\\n'.join(m['content'] for m in messages)
    return '<｜begin▁of▁sentence｜><｜User｜>' + text + '<｜Assistant｜><think>\\n'

'''+source[b:]
    ast.parse(source);(folder/'server.py').write_text(source)
    meeting=(ROOT/'meeting-base.py').read_text().replace('127.0.0.1:8080','127.0.0.1:8180').replace('8090','8290')
    (folder/'meeting.py').write_text(meeting)
    command=['docker','run','-d','--name',NAME,'--network','host','--device','/dev/dri:/dev/dri','--security-opt','no-new-privileges:true','--log-opt','max-size=5m','-e','PORT=8180','-e',f'RKLLM_CONTEXT={CONTEXT}',
        '-v',str(path.parent)+':/app/llm/models:ro','-v',str(folder/'server.py')+':/app/llm/server.py:ro',
        '-v','/home/sinz/meeting-app/models:/app/meeting/models:ro','-v',str(folder/'data')+':/app/meeting/data','-v',str(folder/'meeting.py')+':/app/meeting/server.py:ro']
    if model['id']=='deepseek15':command+=['-v',str(ROOT/'libchatbridge-special.so')+':/app/llm/lib/libchatbridge.so:ro']
    command+=['--entrypoint','/opt/venv/bin/python','rk3588-meeting:1.0','/app/llm/server.py']
    run(*command);h=ready(8180)
    run('docker','exec','-d',NAME,'/opt/venv/bin/python','/app/meeting/server.py');ready(8290)
    with wave.open('/home/sinz/model-comparison-20261204/meeting-fixture.wav','rb') as w:pcm=w.readframes(w.getnframes())
    req=urllib.request.Request('http://127.0.0.1:8290/internal/transcribe',pcm,{'Content-Type':'application/octet-stream'})
    with urllib.request.urlopen(req,timeout=90) as r:asr=json.load(r)
    assert asr.get('text');save(folder/'asr.json',asr)
    return h

def cleanup(model,phase):
    with (ROOT/model['id']/('container-'+phase+'.log')).open('w') as f:
        subprocess.run(['docker','logs',NAME],stdout=f,stderr=subprocess.STDOUT)
    subprocess.run(['docker','stop','-t','30',NAME]);subprocess.run(['docker','rm',NAME])

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--selection',help='JSON list of model/variant/temperature configurations for validation');args=parser.parse_args()
    ROOT.mkdir(exist_ok=True)
    assert subprocess.check_output(['docker','ps','-q'],text=True).strip()=='','Do not interrupt other services'
    assert not subprocess.check_output(['docker','ps','-aq','--filter','name=^'+NAME+'$'],text=True).strip()
    assert shutil.disk_usage(ROOT).free>1024**3
    for src,dst in [('/app/llm/server.py','server-base.py'),('/app/meeting/server.py','meeting-base.py'),('/app/llm/lib/librkllmrt.so','librkllmrt.so')]:run('docker','cp','rk3588-meeting:'+src,str(ROOT/dst))
    bridge=Path('/home/sinz/rkllm-qwen35/bridge.cpp').read_text();assert 'param.skip_special_token = true;' in bridge
    (ROOT/'bridge-special.cpp').write_text(bridge.replace('param.skip_special_token = true;','param.skip_special_token = false;'))
    run('g++','-std=c++17','-O2','-shared','-fPIC','-I/home/sinz/rkllm-qwen35','-L'+str(ROOT),'-Wl,-rpath,/app/llm/lib',str(ROOT/'bridge-special.cpp'),'-lrkllmrt','-o',str(ROOT/'libchatbridge-special.so'))
    phase='validation' if args.selection else 'matrix'
    selection=json.loads(Path(args.selection).read_text()) if args.selection else None
    save(ROOT/'frozen-spec.json',{'strict':STRICT,'fewshot':EXAMPLES,'screening_cases':CASES,'validation_cases':VALIDATION,'criteria':CRITERIA,'context':CONTEXT,'models':MODELS,'sampling':{'temperatures':[.1,.2],'top_k':20,'top_p':.9,'repeat_penalty':1.05,'seed':'runtime RNG; API exposes no explicit seed'},'budgets':{'nonthinking':600,'deepseek_thinking':1536}})
    progress={'phase':phase,'completed':0,'total':len(selection)*4 if selection else len(MODELS)*8,'results':[],'model_errors':{},'started_monotonic':time.monotonic()}
    save(ROOT/('progress-'+phase+'.json'),progress)
    for model in MODELS:
        configs=[c for c in selection if c['model']==model['id']] if selection else [dict(variant=v,temperature=t) for t in [.1,.2] for v in ['strict','fewshot']]
        if not configs:continue
        folder=ROOT/model['id'];folder.mkdir(exist_ok=True)
        try:
            h=prepare(model);save(folder/('health-'+phase+'.json'),h)
            print('READY '+model['id']+' '+json.dumps(h),flush=True)
            for config in configs:
                for repeat in (range(2) if selection else range(1)):
                    for index,(title,text) in enumerate(VALIDATION if selection else CASES):
                        key=f'{phase}-{config["variant"]}-t{config["temperature"]:.1f}-r{repeat}-c{index}'
                        progress['active']={'model':model['id'],'configuration':key,'case':title};save(ROOT/('progress-'+phase+'.json'),progress)
                        print('START '+model['id']+' '+key,flush=True)
                        item=generate(model,config['variant'],config['temperature'],title,text,phase,repeat)
                        save(folder/(key+'.json'),item)
                        progress['completed']+=1
                        brief={k:item.get(k) for k in ['model','variant','temperature','case','repeat','error','wall_seconds','near_limit']}
                        brief['file']=model['id']+'/'+key+'.json';brief['speed']=item.get('metrics',{}).get('tokens_per_second');brief['json_ok']=item.get('automatic_checks',{}).get('json_valid')
                        progress['results'].append(brief);save(ROOT/('progress-'+phase+'.json'),progress)
                        print('DONE '+json.dumps(brief,ensure_ascii=False),flush=True)
        except Exception as error:
            progress['model_errors'][model['id']]=str(error);print('MODEL ERROR '+model['id']+' '+str(error),flush=True)
        finally:
            cleanup(model,phase);save(ROOT/('progress-'+phase+'.json'),progress)
    progress['finished']=True;progress.pop('active',None);progress['free_bytes_after']=shutil.disk_usage(ROOT).free;save(ROOT/('progress-'+phase+'.json'),progress)
    assert subprocess.check_output(['docker','ps','-q'],text=True).strip()==''
    print('FINISHED '+json.dumps({'completed':progress['completed'],'total':progress['total'],'errors':progress['model_errors']}),flush=True)

if __name__=='__main__':main()
