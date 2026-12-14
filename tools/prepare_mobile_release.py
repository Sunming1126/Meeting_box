"""Create a private, reusable Android release signing identity."""
import json
import os
import secrets
import subprocess
from pathlib import Path

root = Path(__file__).resolve().parents[1]
private = root / '.secrets'
credentials = private / 'android-signing.json'
if not credentials.exists():
    credentials.write_text(json.dumps({'password': secrets.token_urlsafe(32)}, indent=2))
password = json.loads(credentials.read_text())['password']
store = private / 'meeting-release.jks'
if not store.exists():
    env = {**os.environ, 'MEETING_KEY_PASSWORD': password}
    result = subprocess.run([
        r'C:\Users\sun\develop\android-studio\jbr\bin\keytool.exe', '-genkeypair', '-keystore', str(store),
        '-storetype', 'JKS', '-alias', 'meeting', '-keyalg', 'RSA', '-keysize', '3072', '-validity', '10000',
        '-storepass:env', 'MEETING_KEY_PASSWORD', '-keypass:env', 'MEETING_KEY_PASSWORD',
        '-dname', 'CN=Local Meeting, OU=RK3588, O=Local Meeting, C=CN'
    ], env=env, capture_output=True)
    if result.returncode:
        raise RuntimeError('Could not generate Android signing identity')
(root / 'apps/meeting_mobile/android/key.properties').write_text(
    f'storeFile={store.as_posix()}\nstorePassword={password}\nkeyPassword={password}\nkeyAlias=meeting\n', encoding='utf-8')
print('Private release signing identity ready; keep .secrets for future APK updates.')
