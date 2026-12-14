"""Exercise real v2 HTTP routes against isolated retained 2B NPU service."""
import hashlib
import json
import time
import urllib.request
import uuid
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'tests/mobile_offline/20261206'
def call(path,body=None):
    request=urllib.request.Request('http://127.0.0.1:18196'+path,json.dumps(body,ensure_ascii=False).encode() if body is not None else None,{'Content-Type':'application/json','Authorization':'Bearer offline-qa-only-20261206'})
    with urllib.request.urlopen(request,timeout=20) as response:return json.load(response)
def uid():return uuid.uuid4().hex
if __name__=='__main__':
    texts=['会议决定本周先完成录音功能测试，上线日期暂不决定。','由张伟负责测试，周五之前完成。']
    rows=[dict(id=uid(),startSample=i*16000,endSample=(i+1)*16000,rawText=t,text=t) for i,t in enumerate(texts)]
    source={'segments':rows};digest=hashlib.sha256(json.dumps(source,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
    meeting=call('/api/v2/meetings/import',dict(clientMeetingId=uid(),title='隔离盒子v2真实NPU测试',createdMs=1796191200000,timezoneMinutes=480));path='/api/v2/meetings/'+meeting['id']
    batch=dict(operationId=uid(),baseServerRevision=0,clientRevision=2,segments=rows)
    first=call(path+'/transcript-batches',batch);assert first==call(path+'/transcript-batches',batch)
    sealed=call(path+'/seal',dict(operationId=uid(),baseServerRevision=1,clientRevision=2,segmentCount=len(rows),contentHash=digest))
    started=time.monotonic();job=call(path+'/summaries',dict(sourceSnapshotId=sealed['snapshotId'],contentHash=digest,requestId=uid()))
    print('Submitted real 2B NPU summary',flush=True)
    while time.monotonic()-started<300:
        result=call(path+'/summaries/'+job['id'])
        if result['state'] not in ['queued','running']:break
        time.sleep(2)
    report=dict(input=source,result=result,elapsedSeconds=time.monotonic()-started,model='Qwen3.5-2B W8A8 RKLLM NPU',nominalContext=262144,convertedLimit=16384,runtimeContext=4096,fullWindowTested=False,productionChanged=False)
    (OUT/'box-v2-real-summary.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(report,ensure_ascii=False),flush=True)
    assert result['state']=='done',result
