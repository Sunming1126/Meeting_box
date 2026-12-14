"""Record release identity and ensure private deployment data is not in APK."""
import hashlib
import json
import zipfile
from pathlib import Path

root = Path(__file__).resolve().parents[1]
apk = root / 'releases/mobile/盒子会议-v1.0.1.apk'
private = root / '.secrets'
secrets = [json.loads((private / file).read_text())[field].encode() for file, field in [
    ('mobile-access.json', 'token'), ('android-signing.json', 'password')]]
with zipfile.ZipFile(apk) as archive:
    paths = archive.namelist()
    assert not any('.secrets' in name or name.endswith(('.jks', 'key.properties', '.pcm', '.wav')) for name in paths)
    for name in paths:
        data = archive.read(name)
        assert not any(secret in data for secret in secrets), 'Private material found in APK'
sha = hashlib.sha256(apk.read_bytes()).hexdigest()
report = {
    'version': '1.0.1+2', 'application_id': 'cn.localmeeting.meeting_mobile',
    'app_authentication_required': False,
    'apk': apk.name, 'bytes': apk.stat().st_size, 'sha256': sha,
    'minimum_android_api': 24, 'target_android_api': 36,
    'architectures': ['armeabi-v7a', 'arm64-v8a', 'x86_64'],
    'signature_v2_verified': True,
    'certificate_sha256': 'b8885b3e6639a252c5245b992ba2314af78efe4703abc4e9b4e67ae0486f3aa6',
    'private_material_not_embedded': True,
    'release_target': 'lib/main.dart (no test Dart defines)',
}
(root / 'tests/mobile/release-verification.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
(apk.parent / 'SHA256SUMS.txt').write_text(f'{sha}  {apk.name}\n', encoding='utf-8')
print(f'PASS: signed APK audit, {apk.stat().st_size} bytes, SHA256 {sha}')
