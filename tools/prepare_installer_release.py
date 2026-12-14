"""Prepare only the signed ARM64 APK, public metadata, page and LAN QR."""
import hashlib
import json
import argparse
import re
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'tools/installer-deps'))
import qrcode
from qrcode.image.pure import PyPNGImage

OUT = ROOT/'releases/installer'
parser = argparse.ArgumentParser()
parser.add_argument('--release-dir', type=Path, default=ROOT/'releases/mobile/v1.6.0')
parser.add_argument('--url', default='http://192.168.50.1:8093/')
parser.add_argument('--wifi', default='BoxMeeting-3588 Wi-Fi')
args = parser.parse_args()
SOURCE = args.release_dir
URL = args.url
OUT.mkdir(exist_ok=True)
manifest = json.loads((SOURCE/'APK校验信息.json').read_text(encoding='utf-8'))
apk = SOURCE/manifest['file']
with apk.open('rb') as stream:
    sha = hashlib.file_digest(stream, 'sha256').hexdigest()
assert sha == manifest['sha256'] and apk.stat().st_size == manifest['bytes']
release = dict(version=manifest['version'].split('+')[0], versionCode=int(re.search(r"versionCode='(\d+)'", manifest['package'])[1]), abi='arm64-v8a', bytes=apk.stat().st_size,
               sha256=sha, download='/app.apk', pageUrl=URL)
# Keep one existing local APK; deployment reads it directly, no duplicate 209MB copy.
(OUT/'release.json').write_text(json.dumps(release, ensure_ascii=False, indent=2), encoding='utf-8')
html = (ROOT/'apps/distribution/web/index.html').read_text(encoding='utf-8')
for token, value in {'VERSION':release['version'], 'SIZE':str(round(release['bytes']/1024**2)), 'URL':URL, 'SHA':sha, 'WIFI':args.wifi}.items():
    html = html.replace('@@'+token+'@@', value)
(OUT/'index.html').write_text(html, encoding='utf-8')
qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=10, border=4)
qr.add_data(URL); qr.make(fit=True)
with (OUT/'qr.png').open('wb') as stream:
    qr.make_image(image_factory=PyPNGImage).save(stream)
print(json.dumps(dict(release=release, output=str(OUT)), ensure_ascii=False))
