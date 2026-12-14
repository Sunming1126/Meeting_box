"""Real emulator captures with explicitly synthetic QA rows, never production data."""
import json
import sys
import subprocess
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'tests/mobile_offline/20261206/reference'
ADB = 'C:/Users/sun/AppData/Local/Android/Sdk/platform-tools/adb.exe'
FLUTTER = 'C:/Users/sun/develop/flutter/bin/flutter.bat'
PKG = 'cn.localmeeting.meeting_mobile.debug'
def adb(*args):
    return subprocess.check_output([ADB, '-s', 'emulator-5556', *args])
if __name__ == '__main__':
    OUT.mkdir(parents=True, exist_ok=True)
    collaboration = len(sys.argv) > 1 and sys.argv[1] == 'collaboration'
    testfile = 'integration_test/unified_collaboration_test.dart' if collaboration else 'integration_test/reference_layout_test.dart'
    logfile = 'collaboration.log' if collaboration else 'integration.log'
    process = subprocess.Popen(['cmd.exe','/d','/c',FLUTTER,'test',testfile,'-d','emulator-5556','--no-enable-impeller','--reporter','expanded'],cwd=ROOT/'apps/meeting_mobile',stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,encoding='utf-8',errors='replace',bufsize=1)
    report = False
    with (OUT/logfile).open('w',encoding='utf-8') as log:
        for line in process.stdout:
            log.write(line); log.flush()
            if 'REFERENCE_CAPTURE ' in line:
                name=line.split('REFERENCE_CAPTURE ',1)[1].strip()
                assert name in ['home','meetings','profile','personal','sharing-offline','sharing-connected']
                adb('shell','pm','grant',PKG,'android.permission.RECORD_AUDIO')
                (OUT/f'{name}.png').write_bytes(adb('exec-out','screencap','-p'))
                adb('shell','run-as',PKG,'touch',f'files/reference-{name}-ready')
                print('Captured '+name,flush=True)
            marker = 'MOBILE_QA_COLLAB_REPORT ' if collaboration else 'REFERENCE_LAYOUT_REPORT '
            if marker in line:
                data=json.loads(line.split(marker,1)[1]);(OUT/('collaboration-result.json' if collaboration else 'result.json')).write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8');report=True
            if any(x in line for x in ['Built ','[E]','All tests passed','EXCEPTION','Error:']): print(line,end='',flush=True)
    code=process.wait()
    assert code==0 and report, (code,report)
