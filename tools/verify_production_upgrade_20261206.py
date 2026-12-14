"""HTTP smoke on upgraded service, using a new private synthetic-test account only."""
import hashlib
import json
import secrets
import time
import urllib.error
import urllib.request
import uuid
import wave
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'tests/mobile_offline/20261206'
BASE='http://127.0.0.1:18191';token=''
def call(path,body=None,*,binary=None,headers=None):
    data=binary if binary is not None else json.dumps(body,ensure_ascii=False).encode() if body is not None else None
    h={'Content-Type':'application/octet-stream' if binary is not None else 'application/json'}
    if token:h['Authorization']='Bearer '+token
    if headers:h.update(headers)
    with urllib.request.urlopen(urllib.request.Request(BASE+path,data,h),timeout=45) as response:return json.load(response)
def uid():return uuid.uuid4().hex
account='upgrade_qa_'+secrets.token_hex(6)
health=call('/health');capabilities=call('/api/capabilities');manifest=call('/api/models/mobile-asr/manifest')
report=dict(health=health['status'],boxId=capabilities['boxId'],protocol=capabilities['protocolVersion'],modelVersion=manifest['version'],syntheticInput=True,transport='USB relay; not physical Wi-Fi',productionContainer='rk3588-meeting',runtimeContext=2048,nominalContext=262144,convertedLimit=16384,fullWindowTested=False)
try:
    token=call('/api/account',dict(account=account,password=secrets.token_urlsafe(24)))['token']
    assert call('/api/account')['account']==account
    assert isinstance(call('/api/groups'),list)
    call('/api/organizations')
    for file in manifest['files']:
        request=urllib.request.Request(BASE+file['path'],headers={'Range':'bytes=0-31'})
        with urllib.request.urlopen(request,timeout=10) as response:
            assert response.status==206 and len(response.read())==32
        if file['id'] in ('vad','tokens'):
            with urllib.request.urlopen(BASE+file['path'],timeout=10) as response:assert hashlib.sha256(response.read()).hexdigest()==file['sha256']
    report['modelDistributionVerified']=True
    legacy=call('/api/meetings',dict(title='[升级自检] 旧盒子语音识别',client_created=1796486400))
    path='/api/meetings/'+legacy['id']
    with wave.open(str(ROOT/'tests/meeting/meeting-fixture.wav')) as audio:
        sequence=0
        while pcm:=audio.readframes(32000):
            call(path+'/chunk',binary=pcm,headers={'X-Sequence':str(sequence)});sequence+=1
    legacy=call(path+'/finish',{})
    assert len(legacy['segments'])>=4
    report['legacyAsrSegments']=len(legacy['segments'])
    report['legacyAsrText']=''.join(row['text'] for row in legacy['segments'])
    texts=['会议决定先完成录音功能测试，上线日期暂不决定。','由张伟负责测试，周五之前完成。']
    rows=[dict(id=uid(),startSample=i*16000,endSample=(i+1)*16000,rawText=t,text=t) for i,t in enumerate(texts)]
    digest=hashlib.sha256(json.dumps(dict(segments=rows),ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
    remote=call('/api/v2/meetings/import',dict(clientMeetingId=uid(),title='[升级自检] 新文字同步和NPU总结',createdMs=1796191200000,timezoneMinutes=480));path='/api/v2/meetings/'+remote['id']
    batch=dict(operationId=uid(),baseServerRevision=0,clientRevision=2,segments=rows)
    assert call(path+'/transcript-batches',batch)==call(path+'/transcript-batches',batch)
    sealed=call(path+'/seal',dict(operationId=uid(),baseServerRevision=1,clientRevision=2,segmentCount=2,contentHash=digest))
    job=call(path+'/summaries',dict(sourceSnapshotId=sealed['snapshotId'],contentHash=digest,requestId=uid()))
    started=time.monotonic();print('Legacy ASR and model distribution passed; waiting for formal 2B summary...',flush=True)
    while time.monotonic()-started<300:
        job=call(path+'/summaries/'+job['id'])
        if job['state'] not in ('queued','running'):break
        time.sleep(2)
    report['summary']=job;report['summarySeconds']=time.monotonic()-started
    assert job['state']=='done',job
    assert all(ref['sourceSnapshotId']==sealed['snapshotId'] for item in job['content']['items'] for ref in item['evidence'])
    report['evidenceSnapshotVerified']=True
    report['passed']=True
finally:
    if token:call('/api/logout',{})
    (OUT/'production-upgrade-smoke.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(report,ensure_ascii=False),flush=True)
