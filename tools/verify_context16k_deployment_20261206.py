"""Exercise the authorized formal 16K service; synthetic requests only."""
import json
import urllib.request
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'tests/models/context16k-deployment-20261206'
with urllib.request.urlopen('http://127.0.0.1:18180/health',timeout=5) as response:health=json.load(response)
assert health['context']==16384 and health['model']=='qwen3.5-2b'
fixture=ROOT/'tests/models/context-speed-20261206/4096/round-1-input-3968-request.json'
body=json.loads(fixture.read_text(encoding='utf-8'))
raw=json.dumps(body,ensure_ascii=False).encode()
assert len(body['messages'][1]['content'].encode())>14000
print('16K formal health ready; checking a request exceeding the previous 14KB guard...',flush=True)
request=urllib.request.Request('http://127.0.0.1:18180/v1/chat/completions',raw,{'Content-Type':'application/json'})
with urllib.request.urlopen(request,timeout=180) as response:result=json.load(response)
assert result['usage']['prompt_tokens']==3967 and result['choices'][0]['finish_reason']=='stop'
(OUT/'long-request-production-result.json').write_text(json.dumps(dict(context=health['context'],requestBytes=len(raw),response=result),ensure_ascii=False,indent=2),encoding='utf-8')
print('Former byte guard lifted; full3967 input tokens processed. Testing old ASR and new meeting summary...',flush=True)
source=(ROOT/'tools/verify_production_upgrade_20261206.py').read_text(encoding='utf-8')
source=source.replace("OUT=ROOT/'tests/mobile_offline/20261206'","OUT=ROOT/'tests/models/context16k-deployment-20261206'")
source=source.replace('runtimeContext=2048','runtimeContext=16384')
source=source.replace('production-upgrade-smoke.json','production16k-smoke.json')
exec(compile(source,str(ROOT/'tools/verify_production_upgrade_20261206.py'),'exec'))
