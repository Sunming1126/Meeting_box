"""Isolated five-model test; restores the existing production container unchanged."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import threading
import time
import urllib.request

sys.path.insert(0, '/home/sinz/prompt-matrix-20261205')
import run_prompt_matrix_20261205 as bench

ROOT = Path('/home/sinz/meeting-five-person-20261209')
PRODUCTION = 'rk3588-meeting'
bench.ROOT = ROOT
bench.NAME = 'rk3588-five-person-test'
bench.CONTEXT = 4096


def health(port):
    with urllib.request.urlopen(f'http://127.0.0.1:{port}/health', timeout=5) as response:
        return json.load(response)


def generate(model):
    instruction = (ROOT/'proposed-system-prompt.txt').read_text()
    transcript = (ROOT/'input.txt').read_text()
    user = '会议日期：2026-12-09（星期三，Asia/Shanghai）\n\n会议逐字稿：\n<transcript>\n'+transcript+'\n</transcript>'
    thinking = model['id'] == 'deepseek15'
    payload = {'messages': [{'role': 'system', 'content': instruction}, {'role': 'user', 'content': user}],
               'temperature': .1, 'max_tokens': 1536, 'enable_thinking': thinking, 'stream': True}
    folder = ROOT/model['id']
    bench.save(folder/'request.json', payload)
    item = {'model': model, 'context': 4096, 'max_tokens': 1536, 'temperature': .1,
            'thinking': thinking, 'synthetic': True, 'memory_before': bench.memory()}
    started = time.monotonic()
    stop = threading.Event()
    samples = []
    def monitor():
        while not stop.is_set():
            samples.append(bench.memory())
            stop.wait(.5)
    thread = threading.Thread(target=monitor)
    thread.start()
    raw = ''
    first = None
    done = False
    final = None
    try:
        request = urllib.request.Request('http://127.0.0.1:8180/v1/chat/completions', json.dumps(payload).encode(), {'Content-Type': 'application/json'})
        with (folder/'events.sse').open('wb') as log, (folder/'stream.txt').open('w') as partial:
            with urllib.request.urlopen(request, timeout=900) as response:
                for line in response:
                    log.write(line); log.flush()
                    if time.monotonic()-started > 900:
                        raise TimeoutError('900-second generation limit')
                    if not line.startswith(b'data: '):
                        continue
                    value = line[6:].decode().strip()
                    if value == '[DONE]':
                        done = True
                        break
                    event = json.loads(value)
                    if 'error' in event:
                        raise RuntimeError(str(event['error']))
                    choice = event['choices'][0]
                    piece = choice['delta'].get('content', '')
                    raw += piece
                    partial.write(piece); partial.flush()
                    visible = raw.split('</think>', 1)[-1] if '</think>' in raw else ('' if thinking else raw)
                    if visible.strip() and first is None:
                        first = time.monotonic()-started
                    if choice.get('finish_reason'):
                        final = event
        assert done and final, 'Incomplete SSE stream'
        answer = raw.split('</think>', 1)[-1] if '</think>' in raw else ('' if thinking else raw)
        for token in ['<｜end▁of▁sentence｜>', '<|im_end|>', '<|endoftext|>']:
            answer = answer.replace(token, '')
        item.update(raw_text=raw, final_text=answer.strip(), first_final_s=first,
                    usage=final.get('usage'), metrics=final.get('metrics'), finish_reason=final['choices'][0]['finish_reason'])
        item['near_limit'] = item['usage']['completion_tokens'] >= 1535
        item['prompt_plus_budget_within_context'] = item['usage']['prompt_tokens']+1536 <= 4096
        (folder/'answer.md').write_text(answer.strip())
    except Exception as error:
        item.update(error=str(error), raw_text=raw)
    finally:
        stop.set(); thread.join()
        item.update(wall_seconds=time.monotonic()-started, memory_after=bench.memory(),
                    minimum_available_kib=min((s['MemAvailable'] for s in samples), default=0),
                    minimum_swap_free_kib=min((s['SwapFree'] for s in samples), default=0))
        bench.save(folder/'result.json', item)
    return {k: item.get(k) for k in ['model', 'error', 'wall_seconds', 'usage', 'metrics', 'near_limit', 'prompt_plus_budget_within_context']}


def main():
    initial = health(8080)
    assert initial['model'] == 'qwen3.5-2b' and initial['context'] == 16384 and not initial['busy'], initial
    assert not subprocess.check_output(['docker', 'ps', '-aq', '--filter', 'name=^'+bench.NAME+'$'], text=True).strip()
    status = {'initial_health': initial, 'finished': False, 'results': [], 'configuration': {'context':4096,'temperature':.1,'max_tokens':1536},
              'input_sha256': hashlib.sha256((ROOT/'input.txt').read_bytes()).hexdigest()}
    bench.save(ROOT/'status.json', status)
    # Reuse previously verified template sources and DeepSeek special-token bridge.
    for name in ['server-base.py','meeting-base.py','libchatbridge-special.so']:
        (ROOT/name).write_bytes((Path('/home/sinz/prompt-matrix-20261205')/name).read_bytes())
    try:
        subprocess.run(['docker','stop','-t','30',PRODUCTION], check=True)
        assert not subprocess.check_output(['docker','ps','-q'],text=True).strip(), 'Other active containers; abort'
        for model in bench.MODELS:
            status['active'] = model['id']; bench.save(ROOT/'status.json',status)
            print('START '+model['id'],flush=True)
            try:
                h = bench.prepare(model)
                bench.save(ROOT/model['id']/'health.json', h)
                status['results'].append(generate(model))
                print('DONE '+json.dumps(status['results'][-1]),flush=True)
            except Exception as error:
                status['results'].append({'model':model['id'],'error':str(error)})
                print('ERROR '+model['id']+' '+str(error),flush=True)
            finally:
                bench.cleanup(model,'five-person')
                bench.save(ROOT/'status.json',status)
    finally:
        # Start the original container, preserving its environment/mounts/16K context.
        subprocess.run(['docker','start',PRODUCTION],check=True)
        for _ in range(180):
            try:
                restored = health(8080)
                if restored['model']=='qwen3.5-2b' and restored['context']==16384 and not restored['busy']:
                    status['restored_health']=restored
                    break
            except Exception:
                pass
            time.sleep(1)
        assert 'restored_health' in status, 'Production recovery needs attention'
        status.pop('active',None); status['finished']=True; bench.save(ROOT/'status.json',status)
        print('RESTORED '+json.dumps(status['restored_health']),flush=True)


if __name__=='__main__':
    main()
