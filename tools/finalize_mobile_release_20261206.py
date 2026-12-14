import hashlib
import json
import shutil
import subprocess
import zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
SOURCE=ROOT/'apps/meeting_mobile/build/app/outputs/flutter-apk'
DEST=ROOT/'releases/mobile/v1.4.0';DEST.mkdir(parents=True,exist_ok=True)
SDK=Path('C:/Users/sun/AppData/Local/Android/Sdk/build-tools/36.0.0')
reports=[]
for abi,label in [('arm64-v8a','arm64'),('armeabi-v7a','arm32'),('x86_64','x86_64模拟器')]:
    source=SOURCE/f'app-{abi}-release.apk'
    verification=subprocess.run(['cmd.exe','/d','/c',str(SDK/'apksigner.bat'),'verify','--verbose','--print-certs',str(source)],capture_output=True,text=True,encoding='utf-8',errors='replace',check=True)
    assert 'Verified using v2 scheme (APK Signature Scheme v2): true' in verification.stdout
    badging=subprocess.check_output([str(SDK/'aapt.exe'),'dump','badging',str(source)],text=True,encoding='utf-8',errors='replace')
    package=next(line for line in badging.splitlines() if line.startswith('package:'))
    assert "name='cn.localmeeting.meeting_mobile'" in package and "versionName='1.4.0'" in package
    with zipfile.ZipFile(source) as archive:
        names=archive.namelist()
        forbidden=[name for name in names if name.endswith(('.onnx','.rkllm','.gguf','.jks','.keystore','.sqlite','.pcm','.wav')) or '.secrets/' in name or name.endswith('key.properties')]
        assert not forbidden,forbidden
        assert f'lib/{abi}/libapp.so' in names
        assert any('sherpa' in name and name.startswith('lib/'+abi+'/') for name in names)
        assert any('sqlite3' in name and name.startswith('lib/'+abi+'/') for name in names)
    destination=DEST/f'盒子会议-v1.4.0-{label}.apk';shutil.copyfile(source,destination)
    cert=next(line.split(': ',1)[1] for line in verification.stdout.splitlines() if 'certificate SHA-256 digest:' in line)
    reports.append(dict(abi=abi,file=destination.name,bytes=destination.stat().st_size,sha256=hashlib.sha256(destination.read_bytes()).hexdigest(),package=package,signerSha256=cert,signatureV2=True,noModelOrSigningFiles=True))
report=dict(version='1.4.0+8',apkReports=reports,flutterAnalyze='passed',clientTests=14,backendTests=13,emulator='RK3588_HuiYi_QA Android16 x86_64 / emulator-5556',realBox='RK3588 8GB / isolated Qwen3.5-2B NPU, context4096',releaseInstalled='x86_64 variant installed and cold launched; screenshot release-home.png',physicalArmPhoneTested=False,productionContainer='remains stopped; not replaced',buildRetry='First --no-pub release had stale integration-test registrant; normal build regenerated release plugin list and passed. No SDK or generated registrant manually modified.')
(ROOT/'tests/mobile_offline/20261206/release-verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
(DEST/'APK校验信息.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(reports,ensure_ascii=False,indent=2))
