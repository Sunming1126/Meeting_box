"""Local CPU MoE evaluation with explicit context and memory measurements."""
from pathlib import Path
import hashlib
import json
import os
import subprocess
import threading
import time
import urllib.request
from compare_qwen35_20261202 import CASES, INSTRUCTION, memory

ROOT = Path('/home/sinz/qwen15-moe-test-20261204')
BASE = 'http://127.0.0.1:8180'


def process_memory(pid):
    result = {}
    try:
        for line in Path(f'/proc/{pid}/status').read_text().splitlines():
            key = line.split(':',1)[0]
            if key in ('VmRSS','VmHWM','VmSwap'):
                result[key] = int(line.split()[1])
        for line in Path(f'/proc/{pid}/io').read_text().splitlines():
            if line.startswith('read_bytes:'):
                result['read_bytes'] = int(line.split()[1])
    except FileNotFoundError:
        pass
    return result


def get(path):
    with urllib.request.urlopen(BASE+path,timeout=5) as r:
        return json.load(r)


def inference(text, title):
    prompt = '<|im_start|>system\n'+INSTRUCTION+'<|im_end|>\n<|im_start|>user\n'+text+'<|im_end|>\n<|im_start|>assistant\n'
    payload = {'prompt':prompt,'n_predict':600,'temperature':0,'top_k':1,'top_p':.9,
               'repeat_penalty':1.05,'cache_prompt':False,'stream':True,'seed':0,
               'return_tokens':True,'stop':['<|im_end|>','<|endoftext|>']}
    req = urllib.request.Request(BASE+'/completion',json.dumps(payload).encode(),{'Content-Type':'application/json'})
    started = time.monotonic()
    output, first, final, error = '', None, None, None
    seen_tokens = []
    try:
        with urllib.request.urlopen(req,timeout=300) as r:
            for line in r:
                if time.monotonic()-started > 300:
                    raise TimeoutError('Exceeded 300 seconds; not a complete summary')
                if not line.startswith(b'data:'):
                    continue
                data = line[5:].decode().strip()
                if data == '[DONE]':
                    break
                event = json.loads(data)
                if 'error' in event:
                    raise RuntimeError(event['error'])
                piece = event.get('content','')
                output += piece
                seen_tokens.extend(event.get('tokens',[]))
                if piece and first is None:
                    first = time.monotonic()-started
                    print('FIRST TEXT '+title+': '+str(round(first,2))+' seconds',flush=True)
                if event.get('stop'):
                    final = event
    except Exception as exc:
        error = str(exc)
    elapsed = time.monotonic()-started
    return {'wall_seconds':elapsed,'first_text_s':first,'text':output,'final_event':final,
            'stream_token_count':len(seen_tokens),'error':error,
            'complete':bool(final and not final.get('stopped_limit') and final.get('stop_type')!='limit' and not error)}


def main():
    assert subprocess.check_output(['docker','ps','-q'],text=True).strip() == '', 'Keep all production/test containers stopped'
    manifest = json.loads((ROOT/'manifest.json').read_text())[0]
    model = ROOT/'models'/manifest['filename']
    assert model.stat().st_size == manifest['size']
    with model.open('rb') as f:
        assert hashlib.file_digest(f,'sha256').hexdigest() == manifest['sha256']
    assert (ROOT/'runtime-provenance.json').is_file(), 'Wait for the CPU build to finish'
    command = [str(ROOT/'build/bin/llama-server'), '--model',str(model),'--host','127.0.0.1','--port','8180',
        '--ctx-size','2048','--parallel','1','--threads','4','--threads-batch','4',
        '--gpu-layers','0','--batch-size','64','--ubatch-size','32','--flash-attn','on',
        '--cache-type-k','q8_0','--cache-type-v','q8_0','--no-warmup']
    result = {'model':manifest,'runtime':json.loads((ROOT/'runtime-provenance.json').read_text()),
        'context':{'original':32768,'configured':2048,'parallel':1,'kv_type':'q8_0'},
        'backend':'CPU, four A76 cores; NPU not used','asr_concurrent':False,
        'command':command,'instruction':INSTRUCTION,'memory_before_load':memory(),'cases':[]}
    samples, stop = [], threading.Event()
    proc = None
    def save():
        (ROOT/'result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2))
    try:
        with (ROOT/'server.log').open('w') as log:
            env = dict(os.environ,OMP_NUM_THREADS='4')
            proc = subprocess.Popen(command,stdout=log,stderr=subprocess.STDOUT,env=env,
                preexec_fn=lambda:os.sched_setaffinity(0,{4,5,6,7}))
            def monitor():
                while not stop.is_set():
                    samples.append({'system':memory(),'process':process_memory(proc.pid)})
                    stop.wait(.5)
            thread = threading.Thread(target=monitor)
            thread.start()
            loaded = False
            for _ in range(180):
                if proc.poll() is not None:
                    raise RuntimeError('CPU runtime exited during loading; see server.log')
                try:
                    health = get('/health')
                    if health.get('status') in ('ok','ready'):
                        loaded = True
                        break
                except Exception:
                    pass
                time.sleep(1)
            assert loaded, 'Model did not become ready within 180 seconds'
            result['props'] = get('/props')
            result['memory_after_load'] = memory()
            print('READY: Qwen1.5-MoE-A2.7B-Chat IQ3_XXS CPU / context 2048',flush=True)
            for title,text in CASES:
                print('START '+title,flush=True)
                before = process_memory(proc.pid)
                output = inference(text,title)
                output['process_before'] = before
                output['process_after'] = process_memory(proc.pid)
                result['cases'].append({'name':title,'input':text,**output})
                save()
                print(json.dumps({'name':title,**output},ensure_ascii=False),flush=True)
                if output['error']:
                    break
    except Exception as exc:
        result['error'] = str(exc)
        raise
    finally:
        stop.set()
        if 'thread' in locals():
            thread.join()
        if proc and proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=20)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
        result['memory_after_stop'] = memory()
        result['peak_process_rss_kib'] = max((s['process'].get('VmHWM',0) for s in samples),default=0)
        result['minimum_available_kib'] = min((s['system']['MemAvailable'] for s in samples),default=0)
        result['minimum_swap_free_kib'] = min((s['system']['SwapFree'] for s in samples),default=0)
        save()
        print('STOPPED: CPU runtime; production remains stopped',flush=True)


if __name__ == '__main__':
    main()
