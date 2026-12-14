"""Stage synthetic fixtures only after Flutter installs its test APK; capture actual Android results."""
import json
import subprocess
import wave
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'tests/mobile_offline/20261206'
APP=ROOT/'apps/meeting_mobile'
ADB=['adb','-s','emulator-5556']
PKG='cn.localmeeting.meeting_mobile.debug'

def adb(*args):return subprocess.check_output(ADB+list(args),text=True,timeout=45).strip()
def stage():
    uid=adb('shell','stat','-c','%u','/data/user/0/'+PKG);assert uid.isdigit()
    files='/data/user/0/'+PKG+'/files';model=files+'/asr_models/sensevoice-20240717-int8';fixture=files+'/test-fixtures/asr'
    adb('shell','mkdir','-p',model,fixture)
    for name,source in [('model.int8.onnx','sense-voice/model.int8.onnx'),('tokens.txt','sense-voice/tokens.txt'),('silero_vad.onnx','silero_vad.onnx')]:
        adb('shell','cp','/data/local/tmp/huiyi-models/'+source,model+'/'+name)
    local=OUT/'fixture';local.mkdir(parents=True,exist_ok=True)
    with wave.open(str(ROOT/'tests/meeting/meeting-fixture.wav')) as audio:
        assert audio.getframerate()==16000 and audio.getsampwidth()==2 and audio.getnchannels()==1
        index=0
        while data:=audio.readframes(480000):
            target=local/f'{index:06d}.pcm';target.write_bytes(data)
            adb('push',str(target),fixture+'/'+target.name);index+=1
    adb('shell','chown','-R',uid+':'+uid,files+'/asr_models',files+'/test-fixtures')
    adb('shell','restorecon','-RF',files+'/asr_models',files+'/test-fixtures')
    adb('shell','run-as',PKG,'touch',fixture+'/ready')
    # adb push may preserve a prior install's SELinux category on its temporary inode.
    # Match a file created by the current app UID; never disable SELinux.
    label=next(word for word in adb('shell','ls','-Z',fixture+'/ready').split() if word.startswith('u:object_r:app_data_file:'))
    adb('shell','chcon','-R',label,files+'/asr_models',files+'/test-fixtures')
    print('Staged verified SenseVoice/VAD and synthetic PCM in the project debug app only',flush=True)

if __name__=='__main__':
    OUT.mkdir(parents=True,exist_ok=True)
    adb('root')
    cmd=['cmd.exe','/d','/c','flutter','test','integration_test/phone_asr_test.dart','-d','emulator-5556','--no-pub','--no-enable-impeller','--reporter','expanded']
    process=subprocess.Popen(cmd,cwd=APP,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,encoding='utf-8',errors='replace',bufsize=1)
    report=False;staged=False
    with (OUT/'phone-asr-integration.log').open('w',encoding='utf-8') as log:
        for line in process.stdout:
            log.write(line);log.flush();print(line,end='',flush=True)
            if 'MOBILE_QA_STAGE_REQUEST' in line and not staged:stage();staged=True
            if 'MOBILE_QA_ASR_REPORT ' in line:
                data=json.loads(line.split('MOBILE_QA_ASR_REPORT ',1)[1]);(OUT/'phone-asr-result.json').write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8');report=True
    code=process.wait();assert code==0 and report,('Android ASR QA failed',code,report)
