"""Create explicitly synthetic HuiYi session files; preserve speech content and names."""
import datetime
import hashlib
import json
import re
import subprocess
from pathlib import Path
from compare_qwen35_20261202 import CASES

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'tests/huiyi/seed'
OUT.mkdir(parents=True,exist_ok=True)
MODELS=['qwen08','qwen2b','qwen317b','qwen253b','deepseek15']
start=datetime.datetime(2026,12,2,6,0,tzinfo=datetime.timezone.utc)
manifest=[]
for mid in MODELS:
    for index,(title,text) in enumerate(CASES,1):
        turns=re.split(r'(?=(?:张伟|李明|王芳|甲|乙|主持人)：)',text)
        voices={};lines=[];joined=[]
        for turn in filter(None,turns):
            who,speech=turn.split('：',1)
            voice=voices.setdefault(who,len(voices)+1)
            # Two adjacent speech chunks let the original application's voice-number
            # threshold retain explicitly named speakers even with one speaking turn.
            chunks=[s for s in re.findall(r'[^，。；]+[，。；]?',speech) if s]
            assert ''.join(chunks)==speech
            joined.append(who+'：'+''.join(chunks))
            for chunk in chunks:
                i=len(lines)
                lines.append({'id':f'L{i+1}','t':i*4.0,'end':i*4.0+3.5,'speaker':'them','src':chunk,'srcLang':'zh-CN','dstLang':'zh-CN','voice':voice})
        assert ''.join(joined)==text
        sid=f'huiyi-repro-{mid}-c{index}'
        end=start+datetime.timedelta(seconds=len(lines)*4+5)
        session={'id':sid,'title':f'{mid} · {title}','startedAt':start.isoformat().replace('+00:00','Z'),'endedAt':end.isoformat().replace('+00:00','Z'),'lines':lines,'hasAudio':False,'templateId':'general','voiceNames':{str(v):k for k,v in voices.items()},'renamed':True}
        dest=OUT/'Sessions'/sid;dest.mkdir(parents=True,exist_ok=True)
        (dest/'session.json').write_text(json.dumps(session,ensure_ascii=False),encoding='utf-8')
        manifest.append({'id':sid,'model':mid,'case':index,'title':title,'original_text':text,'synthetic_timestamps':True,'sha256':hashlib.sha256(text.encode()).hexdigest()})
(OUT/'fixtures.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
settings={'providers':[{'id':'rkbox-local','preset':'ollama','name':'RK3588本地测试','baseUrl':'http://10.0.2.2:18181/v1','model':'qwen3.5-0.8b'}],'activeProviderId':'rkbox-local','uiLanguage':'zh-CN','target':'zh-CN','notesLanguage':'zh-CN','onboardingDone':True,'translationOn':False,'liveNotes':False,'speakerVoices':True,'redoSpeakers':True,'asrModel':'sensevoice','keepAudio':False}
(OUT/'settings.json').write_text(json.dumps(settings,ensure_ascii=False),encoding='utf-8')
print('Created 10 synthetic sessions, anchored 2026-12-02 14:00 Asia/Shanghai; expected Friday Dec 4, next Tuesday Dec 8')
