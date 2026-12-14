import requests,json,time,wave,sys
from pathlib import Path
sys.stdout.reconfigure(encoding='utf-8')
root=Path(__file__).resolve().parents[2]
cred=json.loads((root/'.secrets/public-access.json').read_text())
base=cred['url'].rstrip('/')
s=requests.Session();s.trust_env=False;s.auth=(cred['username'],cred['password'])
unauth=requests.get(base+'/health',timeout=20);assert unauth.status_code==401,unauth.status_code
health=s.get(base+'/health',timeout=20);print('TLS_AND_AUTH',health.status_code,health.text,flush=True);health.raise_for_status()
assert s.post(base+'/api/meetings',json={},headers={'Origin':'https://untrusted.invalid'},timeout=20).status_code==403
h={'Origin':base}
r=s.post(base+'/api/meetings',json={'title':'[公网合成测试] 会议链路'},headers=h,timeout=20);r.raise_for_status();ident=r.json()['id'];path=base+'/api/meetings/'+ident
with wave.open(str(root/'tests/meeting/meeting-fixture.wav')) as w:raw=b'\0'*32000+w.readframes(w.getnframes())+b'\0'*32000
start=time.monotonic()
for seq,off in enumerate(range(0,len(raw),32000)):
 r=s.post(path+'/chunk',data=raw[off:off+32000],headers={**h,'Content-Type':'application/octet-stream','X-Sequence':str(seq)},timeout=120);r.raise_for_status()
r=s.post(path+'/finish',json={},headers=h,timeout=120);r.raise_for_status();d=r.json()
assert '周五' in ''.join(x['text'] for x in d['segments']),d
print('PUBLIC_ASR_OK',len(d['segments']),'segments',round(time.monotonic()-start,2),'s',flush=True)
r=s.post(path+'/summary',json={},headers=h,timeout=20);r.raise_for_status()
for _ in range(150):
 time.sleep(2);r=s.get(path,timeout=20);r.raise_for_status();d=r.json()
 if d['summary_state']!='running':break
assert d['summary_state']=='done',d.get('error')
assert '周五' in d['summary'] and '本地' in d['summary']
(root/'tests/meeting/public-verification.json').write_text(json.dumps({'url':base,'tls_verified':True,'no_auth_status':401,'bad_origin_status':403,'synthetic_audio':True,'audio_seconds':len(raw)/32000,'total_seconds':time.monotonic()-start,'meeting':d},ensure_ascii=False,indent=2),encoding='utf-8')
print('PUBLIC_END_TO_END_PASSED',flush=True)
