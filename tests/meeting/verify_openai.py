import json,time,requests
from pathlib import Path
from openai import OpenAI
ROOT=Path(__file__).resolve().parents[2]
key=(ROOT/'.secrets/api_key').read_text().strip()
base='https://47.104.9.105/v1'
c=OpenAI(base_url=base,api_key=key,timeout=360,max_retries=0)
r={'base_url':base,'started':time.time()}
assert requests.get(base+'/models',timeout=20).status_code==401
assert requests.get(base+'/models',headers={'Authorization':'Bearer wrong'},timeout=20).status_code==401
r['unauthorized_rejected']=True
r['models']=[m.id for m in c.models.list().data]
t=time.monotonic()
with (ROOT/'tests/meeting/meeting-fixture.wav').open('rb') as audio:
 tr=c.audio.transcriptions.create(model='sensevoice-small',file=audio,response_format='verbose_json')
r['asr']=tr.model_dump();r['asr_seconds']=time.monotonic()-t
assert len(tr.text)>30
out=c.chat.completions.create(model='qwen3.5-2b',messages=[{'role':'user','content':'请用一句中文概括以下会议内容：'+tr.text[:450]}],max_tokens=180,temperature=0)
r['chat']=out.model_dump();assert out.choices[0].message.content
stream=c.chat.completions.create(model='qwen3.5-2b',messages=[{'role':'user','content':'只回答：连接成功'}],max_tokens=30,stream=True)
r['stream_text']=''.join(x.choices[0].delta.content or '' for x in stream if x.choices)
assert r['stream_text']
access=json.loads((ROOT/'.secrets/public-access.json').read_text())
print('Access file fields:',list(access))
r['finished']=time.time()
(ROOT/'tests/meeting/openai-verification.json').write_text(json.dumps(r,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({k:r[k] for k in ['models','asr_seconds','stream_text','unauthorized_rejected']},ensure_ascii=False))
