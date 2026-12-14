"""User-authorized synthetic sample only. API credential read from stdin, never saved."""
import hashlib
import json
from pathlib import Path
import sys
import time
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parents[1]/'tests/models/meeting-five-person-20261209'
URL = 'https://ark.cn-beijing.volces.com/api/plan/v3/chat/completions'


def main():
    key = sys.stdin.read().strip()
    assert key and '\n' not in key, 'Credential missing'
    source = json.loads((ROOT/'qwen2b/request.json').read_text(encoding='utf-8'))
    nonthinking = '--no-thinking' in sys.argv
    out = ROOT/('ark-deepseek-flash-no-thinking' if nonthinking else 'ark-deepseek-flash')
    out.mkdir(exist_ok=True)
    # Retain provider-default reasoning; allow room for reasoning and the full answer.
    # This is a quality reference, not equal-compute benchmarking against RK3588.
    payload = {'model':'deepseek-v4.1-flash','messages':source['messages'],
               'temperature':.1,'max_tokens':8192,'stream':False}
    if nonthinking:
        payload['thinking'] = {'type':'disabled'}
        payload['max_tokens'] = 1536
    (out/'request.json').write_text(json.dumps(payload,ensure_ascii=False,indent=2),encoding='utf-8')
    record = {'url':URL,'requested_model':payload['model'],'temperature':.1,'max_tokens':payload['max_tokens'],
              'thinking':'disabled' if nonthinking else 'provider default','synthetic':True,'messages_match_local':payload['messages']==source['messages'],
              'messages_sha256':hashlib.sha256(json.dumps(payload['messages'],ensure_ascii=False,sort_keys=True).encode()).hexdigest()}
    started = time.monotonic()
    try:
        request = urllib.request.Request(URL,json.dumps(payload,ensure_ascii=False).encode(),
                    {'Content-Type':'application/json','Authorization':'Bearer '+key})
        with urllib.request.urlopen(request,timeout=300) as response:
            record['http_status'] = response.status
            raw = response.read().decode('utf-8')
        result = json.loads(raw.replace(key,'[REDACTED]'))
        record['response'] = result
        message = result['choices'][0]['message']
        (out/'answer.md').write_text(message.get('content') or '',encoding='utf-8')
        (out/'reasoning.txt').write_text(message.get('reasoning_content') or '',encoding='utf-8')
    except urllib.error.HTTPError as error:
        record.update(http_status=error.code,error=error.read().decode('utf-8',errors='replace').replace(key,'[REDACTED]'))
    except Exception as error:
        record['error'] = (type(error).__name__+': '+str(error)).replace(key,'[REDACTED]')
    finally:
        record['wall_seconds'] = time.monotonic()-started
        (out/'result.json').write_text(json.dumps(record,ensure_ascii=False,indent=2),encoding='utf-8')
        result = record.get('response',{})
        print(json.dumps({'http_status':record.get('http_status'),'wall_seconds':record['wall_seconds'],
                          'actual_model':result.get('model'),'usage':result.get('usage'),
                          'finish_reason':result.get('choices',[{}])[0].get('finish_reason'),
                          'error':record.get('error')},ensure_ascii=False),flush=True)


if __name__=='__main__':
    main()
