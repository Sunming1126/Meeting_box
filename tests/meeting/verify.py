import json,time,wave,sys,urllib.request,urllib.error
from pathlib import Path
sys.stdout.reconfigure(encoding='utf-8')
ROOT=Path(__file__).parent
BASE='http://127.0.0.1:8090'
def request(path,data=None,headers=None):
 req=urllib.request.Request(BASE+path,data=data,headers=headers or {})
 with urllib.request.urlopen(req,timeout=180) as r:return json.load(r)
def post(path,data={}):return request(path,json.dumps(data).encode(),{'Content-Type':'application/json'})
for _ in range(60):
 try:request('/health');break
 except Exception:time.sleep(1)
with wave.open(str(ROOT/'meeting-fixture.wav')) as w:
 assert w.getframerate()==16000 and w.getnchannels()==1 and w.getsampwidth()==2
 raw=b'\0'*32000+w.readframes(w.getnframes())+b'\0'*32000
s=post('/api/meetings',{'title':'[合成测试] 项目计划讨论'});ident=s['id'];start=time.monotonic()
for seq,off in enumerate(range(0,len(raw),32000)):
 block=raw[off:off+32000];h={'Content-Type':'application/octet-stream','X-Sequence':str(seq)}
 d=request('/api/meetings/'+ident+'/chunk',block,h)
 if seq==0:
  again=request('/api/meetings/'+ident+'/chunk',block,h);assert again['samples']==d['samples'],'duplicate audio'
  try:request('/api/meetings/'+ident+'/chunk',block,{**h,'X-Sequence':'9'})
  except urllib.error.HTTPError as e:assert e.code==400
  else:raise AssertionError('out of order accepted')
s=post('/api/meetings/'+ident+'/finish');elapsed=time.monotonic()-start
text=''.join(x['text'] for x in s['segments'])
assert '本地' in text and '周五' in text and len(s['segments'])>=2,text
print(json.dumps({'transcript':s,'audio_seconds':len(raw)/32000,'elapsed_seconds':elapsed,'rtf':elapsed/(len(raw)/32000)},ensure_ascii=False),flush=True)
post('/api/meetings/'+ident+'/summary')
for _ in range(240):
 time.sleep(1);s=request('/api/meetings/'+ident)
 if s['summary_state']!='running':break
assert s['summary_state']=='done',s
assert '周五' in s['summary'] and '本地' in s['summary'],s['summary']
report={'synthetic_fixture':True,'audio_seconds':len(raw)/32000,'transcription_seconds':elapsed,'rtf':elapsed/(len(raw)/32000),'meeting':s,'checks':['duplicate-idempotent','sequence-guard','vad-segments','chinese-transcript','real-npu-summary']}
(ROOT/'verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
print('PASS',s['summary'],flush=True)
