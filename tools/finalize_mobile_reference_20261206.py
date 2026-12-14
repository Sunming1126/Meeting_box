"""Verify the reference-layout release; publish ARM64 only."""
import hashlib
import json
import shutil
import subprocess
import zipfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
DEST = ROOT / 'releases/mobile/v1.6.0'
OUT = ROOT / 'tests/mobile_offline/20261206'
SDK = Path('C:/Users/sun/AppData/Local/Android/Sdk/build-tools/36.0.0')

def main():
    source = ROOT/'apps/meeting_mobile/build/app/outputs/flutter-apk/app-arm64-v8a-release.apk'
    signature = subprocess.check_output(['cmd.exe','/d','/c',str(SDK/'apksigner.bat'),'verify','--verbose','--print-certs',str(source)],text=True,encoding='utf-8',errors='replace')
    assert 'Verified using v2 scheme (APK Signature Scheme v2): true' in signature
    cert = next(line.split(': ',1)[1] for line in signature.splitlines() if 'certificate SHA-256 digest:' in line)
    previous = json.loads((ROOT/'releases/mobile/v1.5.0/APK校验信息.json').read_text(encoding='utf-8'))
    assert cert == previous['apkReports'][0]['signerSha256']
    badging = subprocess.check_output([str(SDK/'aapt.exe'),'dump','badging',str(source)],text=True,encoding='utf-8',errors='replace')
    package = next(line for line in badging.splitlines() if line.startswith('package:'))
    assert "name='cn.localmeeting.meeting_mobile'" in package and "versionName='1.6.0'" in package and "versionCode='2010'" in package
    manifest=json.loads((ROOT/'apps/meeting_mobile/android/app/src/main/assets/mobile_asr/manifest.json').read_text(encoding='utf-8'))
    allowed={'assets/mobile_asr/'+e['name']:e for e in manifest}
    with zipfile.ZipFile(source) as z:
        assert z.testzip() is None
        abis={n.split('/')[1] for n in z.namelist() if n.startswith('lib/') and n.endswith('.so')}
        assert abis=={'arm64-v8a'}
        forbidden=[n for n in z.namelist() if n.endswith(('.rkllm','.gguf','.jks','.keystore','.sqlite','.sqlite3','.pcm','.wav','key.properties')) or '.secrets/' in n or n.endswith('.onnx') and n not in allowed]
        assert not forbidden,forbidden
        for name,e in allowed.items():
            assert z.getinfo(name).file_size==e['bytes']
            with z.open(name) as stream: assert hashlib.file_digest(stream,'sha256').hexdigest()==e['sha256']
    evidence={}
    for name in ['integration','collaboration']:
        assert 'All tests passed!' in (OUT/f'reference/{name}.log').read_text(encoding='utf-8-sig')
        evidence[name]=json.loads((OUT/f'reference/{"result" if name=="integration" else "collaboration-result"}.json').read_text(encoding='utf-8'))
    assert 'All tests passed!' in (OUT/'reference-client-tests.log').read_text(encoding='utf-8-sig')
    assert 'No issues found!' in (OUT/'reference-analyze.log').read_text(encoding='utf-8-sig')
    DEST.mkdir(parents=True,exist_ok=True)
    target=DEST/'盒子会议-v1.6.0-arm64.apk'
    shutil.copyfile(source,target)
    with target.open('rb') as stream: sha=hashlib.file_digest(stream,'sha256').hexdigest()
    report=dict(version='1.6.0+10',file=target.name,bytes=target.stat().st_size,sha256=sha,abi='arm64-v8a',package=package,signerSha256=cert,signatureV2=True,clientTests=18,flutterAnalyze='passed',integration=evidence,physicalArmPhoneTested=False,productionBoxTouched=False,referenceImages='docs/mobile-ui-reference-20261206',screenshotsContainSyntheticQaData=True)
    for path in [DEST/'APK校验信息.json',OUT/'reference/release-verification.json']:
        path.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(report,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
