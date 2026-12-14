"""Run actual Android review UI with staged synthetic audio and verified ASR weights."""
import json
import subprocess
from run_phone_asr_qa_20261206 import OUT,APP,adb,stage

if __name__=='__main__':
    adb('root')
    cmd=['cmd.exe','/d','/c','flutter','test','integration_test/offline_review_flow_test.dart','-d','emulator-5556','--no-pub','--no-enable-impeller','--reporter','expanded']
    process=subprocess.Popen(cmd,cwd=APP,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,encoding='utf-8',errors='replace',bufsize=1)
    staged=False;report=False
    with (OUT/'offline-review-integration.log').open('w',encoding='utf-8') as log:
        for line in process.stdout:
            log.write(line);log.flush();print(line,end='',flush=True)
            if 'MOBILE_QA_STAGE_REQUEST' in line and not staged:
                stage()
                adb('shell','pm','grant','cn.localmeeting.meeting_mobile.debug','android.permission.RECORD_AUDIO')
                pkg='cn.localmeeting.meeting_mobile.debug';base='/data/user/0/'+pkg+'/files/test-fixtures/asr'
                print(adb('shell','ls','-lZ',base),flush=True)
                print(adb('shell','run-as',pkg,'ls','-l',base),flush=True)
                adb('shell','run-as',pkg,'touch',base+'/ready-review');staged=True
            if 'MOBILE_QA_REVIEW_REPORT ' in line:
                data=json.loads(line.split('MOBILE_QA_REVIEW_REPORT ',1)[1]);(OUT/'offline-review-result.json').write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8');report=True
    code=process.wait();assert code==0 and report,('Android review QA failed',code,report)
