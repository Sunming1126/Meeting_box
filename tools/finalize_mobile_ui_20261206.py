"""Verify signed 1.5 APKs, bundled ASR allowlist and observed test evidence."""
import hashlib
import json
import shutil
import subprocess
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'apps/meeting_mobile/build/app/outputs/flutter-apk'
DEST = ROOT / 'releases/mobile/v1.5.0'
OUT = ROOT / 'tests/mobile_offline/20261206'
SDK = Path('C:/Users/sun/AppData/Local/Android/Sdk/build-tools/36.0.0')
ASSETS = ROOT / 'apps/meeting_mobile/android/app/src/main/assets/mobile_asr'

def main():
    DEST.mkdir(parents=True, exist_ok=True)
    manifest = json.loads((ASSETS / 'manifest.json').read_text(encoding='utf-8'))
    expected = {'assets/mobile_asr/' + entry['name']: entry for entry in manifest}
    previous = json.loads((ROOT / 'releases/mobile/v1.4.0/APK校验信息.json').read_text(encoding='utf-8'))
    prior_cert = previous['apkReports'][0]['signerSha256']
    reports = []
    for abi, label, code in [('arm64-v8a', 'arm64', 2009)]:
        path = SOURCE / f'app-{abi}-release.apk'
        verification = subprocess.check_output(['cmd.exe', '/d', '/c', str(SDK / 'apksigner.bat'), 'verify', '--verbose', '--print-certs', str(path)], text=True, encoding='utf-8', errors='replace')
        assert 'Verified using v2 scheme (APK Signature Scheme v2): true' in verification
        cert = next(line.split(': ', 1)[1] for line in verification.splitlines() if 'certificate SHA-256 digest:' in line)
        assert cert == prior_cert, 'Must preserve the previous release signing identity'
        badging = subprocess.check_output([str(SDK / 'aapt.exe'), 'dump', 'badging', str(path)], text=True, encoding='utf-8', errors='replace')
        package = next(line for line in badging.splitlines() if line.startswith('package:'))
        assert "name='cn.localmeeting.meeting_mobile'" in package and "versionName='1.5.0'" in package and f"versionCode='{code}'" in package
        with zipfile.ZipFile(path) as archive:
            names = archive.namelist()
            assert archive.testzip() is None
            forbidden = [n for n in names if n.endswith(('.rkllm', '.gguf', '.jks', '.keystore', '.sqlite', '.sqlite3', '.pcm', '.wav')) or '.secrets/' in n or n.endswith(('key.properties', 'local.properties')) or n.endswith('.onnx') and n not in expected]
            assert not forbidden, forbidden
            for name, entry in expected.items():
                assert archive.getinfo(name).file_size == entry['bytes']
                with archive.open(name) as stream:
                    assert hashlib.file_digest(stream, 'sha256').hexdigest() == entry['sha256']
            assert f'lib/{abi}/libapp.so' in names
            assert any('sherpa' in n and n.startswith(f'lib/{abi}/') for n in names)
        target = DEST / f'盒子会议-v1.5.0-{label}.apk'
        shutil.copyfile(path, target)
        with target.open('rb') as stream:
            sha = hashlib.file_digest(stream, 'sha256').hexdigest()
        reports.append(dict(abi=abi, file=target.name, bytes=target.stat().st_size, sha256=sha, package=package, signerSha256=cert, signatureV2=True, onlyDeclaredAsrWeights=True))
    observations = {}
    for name, marker in [('unified-ui-integration.log', 'MOBILE_QA_UNIFIED_REPORT '), ('ui-review-integration.log', 'MOBILE_QA_REVIEW_REPORT '), ('ui-collaboration-integration.log', 'MOBILE_QA_COLLAB_REPORT ')]:
        content = (OUT / name).read_text(encoding='utf-8-sig')
        assert 'All tests passed!' in content, name
        line = next(line for line in content.splitlines() if marker in line)
        observations[name] = json.loads(line.split(marker, 1)[1])
    assert 'All tests passed!' in (OUT / 'ui-client-tests.log').read_text(encoding='utf-8-sig')
    assert 'No issues found!' in (OUT / 'ui-analyze.log').read_text(encoding='utf-8-sig')
    report = dict(version='1.5.0+9', apkReports=reports, clientTests=17, flutterAnalyze='passed',
                  androidIntegration=observations, emulator='RK3588_HuiYi_QA / emulator-5556',
                  speechRecognition='bundled SenseVoice INT8 + Silero VAD, segmented offline, not native streaming',
                  physicalArmPhoneTested=False, productionBox='unchanged Qwen3.5-2B / context16384; no container replacement',
                  releaseColdLaunch='pending separate installed-release verification')
    (DEST / 'APK校验信息.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    (OUT / 'ui-release-verification.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(reports, ensure_ascii=False, indent=2))

if __name__ == '__main__':
    main()
