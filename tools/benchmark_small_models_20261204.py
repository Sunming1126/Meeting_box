"""Same synthetic meetings; SSE also measures DeepSeek time to final answer."""
import argparse
import json
from pathlib import Path
import threading
import time
import urllib.request
from compare_qwen35_20261202 import CASES, INSTRUCTION, memory


def generate(base, text, budget, reasoning, temperature=0):
    payload = {'messages': [{'role': 'system', 'content': INSTRUCTION}, {'role': 'user', 'content': text}],
               'max_tokens': budget, 'temperature': temperature, 'enable_thinking': reasoning, 'stream': True}
    req = urllib.request.Request(base+'/v1/chat/completions', json.dumps(payload).encode(),
                                 {'Content-Type': 'application/json'})
    started = time.monotonic()
    raw, first_final, final_event, done = '', None, {}, False
    with urllib.request.urlopen(req, timeout=300) as response:
        for line in response:
            if not line.startswith(b'data: '):
                continue
            content = line[6:].decode().strip()
            if content == '[DONE]':
                done = True
                break
            event = json.loads(content)
            if 'error' in event:
                raise RuntimeError(event['error'])
            choice = event['choices'][0]
            raw += choice['delta'].get('content', '')
            visible = raw.split('</think>', 1)[1] if reasoning and '</think>' in raw else ('' if reasoning else raw)
            if visible.strip() and first_final is None:
                first_final = time.monotonic()-started
            if choice.get('finish_reason'):
                final_event = event
    assert done and final_event, 'Incomplete stream'
    final_text = raw.split('</think>', 1)[1] if reasoning and '</think>' in raw else ('' if reasoning else raw)
    for special in ('<｜end▁of▁sentence｜>', '<|im_end|>', '<|endoftext|>'):
        final_text = final_text.replace(special, '')
    # Some converted models report one fewer generated token at the cap.
    near_limit = final_event.get('usage', {}).get('completion_tokens', 0) >= budget-1
    return {'max_tokens': budget, 'temperature': temperature, 'near_token_limit': near_limit,
            'enable_thinking': reasoning, 'wall_seconds': time.monotonic()-started,
            'first_final_text_s': first_final, 'raw_text': raw, 'final_text': final_text.strip(),
            'finish_reason': final_event['choices'][0]['finish_reason'],
            'usage': final_event.get('usage'), 'metrics': final_event.get('metrics')}


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--model', required=True)
    p.add_argument('--output', required=True)
    p.add_argument('--temperature', type=float, default=0)
    p.add_argument('--max-tokens', type=int)
    a = p.parse_args()
    reasoning = a.model == 'deepseek15'
    base = 'http://127.0.0.1:8180'
    with urllib.request.urlopen(base+'/health', timeout=10) as r:
        health = json.load(r)
    result = {'synthetic': True, 'model_id': a.model, 'health': health, 'instruction': INSTRUCTION,
              'temperature': a.temperature, 'max_tokens_override': a.max_tokens,
              'memory_before': memory(), 'cases': []}
    samples, stop = [], threading.Event()
    def monitor():
        while not stop.is_set():
            samples.append(memory())
            stop.wait(.25)
    t = threading.Thread(target=monitor)
    t.start()
    def save():
        Path(a.output).write_text(json.dumps(result, ensure_ascii=False, indent=2))
    try:
        for title, text in CASES:
            case = {'name': title, 'input': text, 'attempts': []}
            result['cases'].append(case)
            budgets = [a.max_tokens] if a.max_tokens else ([600, 1536] if reasoning else [600])
            for budget in budgets:
                attempt = generate(base, text, budget, reasoning, a.temperature)
                case['attempts'].append(attempt)
                save()
                print(json.dumps({'model': a.model, 'case': title, 'budget': budget,
                    'seconds': attempt['wall_seconds'], 'finish': attempt['finish_reason'],
                    'speed': attempt['metrics'].get('tokens_per_second'),
                    'final_text': attempt['final_text']}, ensure_ascii=False), flush=True)
                if attempt['finish_reason'] == 'stop' and not attempt['near_token_limit'] and attempt['final_text']:
                    break
    finally:
        stop.set()
        t.join()
        result['memory_after'] = memory()
        result['minimum_available_kib'] = min((s['MemAvailable'] for s in samples), default=0)
        result['minimum_swap_free_kib'] = min((s['SwapFree'] for s in samples), default=0)
        save()


if __name__ == '__main__':
    main()
