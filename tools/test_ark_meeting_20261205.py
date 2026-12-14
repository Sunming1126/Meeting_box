"""Replay synthetic HuiYi prompts to the user-selected API; credential from stdin only."""
import hashlib
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'tests/huiyi/ark-20261205'
URL='https://ark.cn-beijing.volces.com/api/plan/v3/chat/completions'
MODEL='deepseek-v4.1-flash'

def main():
    key=sys.stdin.read().strip()
    assert key and '\n' not in key
    OUT.mkdir(parents=True,exist_ok=True)
    prompts=json.loads((ROOT/'tests/huiyi/default-prompts.json').read_text(encoding='utf-8'))
    for case in ['c2','c1']:
        body=dict(prompts[case]);body['model']=MODEL
        request=urllib.request.Request(URL,json.dumps(body,ensure_ascii=False).encode(),
                    {'Content-Type':'application/json','Authorization':'Bearer '+key})
        started=time.monotonic()
        try:
            with urllib.request.urlopen(request,timeout=240) as response:
                status=response.status;raw=response.read().decode('utf-8')
        except urllib.error.HTTPError as e:
            status=e.code;raw=e.read().decode('utf-8',errors='replace')
        except Exception as e:
            status=0;raw=json.dumps({'error':type(e).__name__+': '+str(e)})
        raw=raw.replace(key,'[REDACTED]')
        try:result=json.loads(raw)
        except ValueError:result={'raw_body':raw}
        record={'case':case,'url':URL,'requested_model':MODEL,'temperature':body['temperature'],
                'prompt_sha256':hashlib.sha256(json.dumps(body['messages'],ensure_ascii=False,sort_keys=True).encode()).hexdigest(),
                'wall_seconds':time.monotonic()-started,'http_status':status,'request':body,'response':result}
        (OUT/(case+'.json')).write_text(json.dumps(record,ensure_ascii=False,indent=2),encoding='utf-8')
        print(json.dumps({'case':case,'status':status,'seconds':round(record['wall_seconds'],2),
                         'response_model':result.get('model'),'usage':result.get('usage'),
                         'error':result.get('error')},ensure_ascii=False),flush=True)
        if status!=200:break

if __name__=='__main__':main()
