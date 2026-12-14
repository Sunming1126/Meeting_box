"""Prepare the explicitly approved bundled phone ASR (never a box LLM).

Use --download on a clean checkout; otherwise copies already verified research files.
Every source is pinned by length and SHA256 even if the upstream URL changes.
"""
import argparse
import hashlib
import json
import shutil
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / 'apps/meeting_mobile/android/app/src/main/assets/mobile_asr'
SOURCE = ROOT / 'downloads/research/huiyi-20261205/models'
SENSE = 'https://huggingface.co/csukuangfj/sherpa-onnx-sense-voice-zh-en-ja-ko-yue-2024-07-17/resolve/main/'
FILES = [
    ('model.int8.onnx', 'sense-voice/model.int8.onnx', 239233841, 'c71f0ce00bec95b07744e116345e33d8cbbe08cef896382cf907bf4b51a2cd51', SENSE + 'model.int8.onnx'),
    ('tokens.txt', 'sense-voice/tokens.txt', 315894, 'f449eb28dc567533d7fa59be34e2abca8784f771850c78a47fb731a31429a1dc', SENSE + 'tokens.txt'),
    ('silero_vad.onnx', 'silero_vad.onnx', 1807522, 'a35ebf52fd3ce5f1469b2a36158dba761bc47b973ea3382b3186ca15b1f5af28', 'https://huggingface.co/csukuangfj/vad/resolve/main/silero_vad.onnx'),
]

def valid(path, size, sha):
    if not path.is_file() or path.stat().st_size != size:
        return False
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest() == sha

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--download', action='store_true')
    args = parser.parse_args()
    ASSETS.mkdir(parents=True, exist_ok=True)
    manifest = []
    for name, relative, size, sha, url in FILES:
        target = ASSETS / name
        if not valid(target, size, sha):
            part = ASSETS / (name + '.part')
            try:
                if valid(SOURCE / relative, size, sha):
                    shutil.copyfile(SOURCE / relative, part)
                elif args.download:
                    with urllib.request.urlopen(url, timeout=60) as response, part.open('wb') as out:
                        shutil.copyfileobj(response, out)
                else:
                    raise RuntimeError(f'{name} missing: rerun with --download')
                if not valid(part, size, sha):
                    raise RuntimeError(f'{name}: checksum mismatch; not published')
                part.replace(target)
            finally:
                part.unlink(missing_ok=True)
        manifest.append(dict(name=name, bytes=size, sha256=sha, source=url))
    (ASSETS / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
    print(f'Verified {len(manifest)} bundled assets ({sum(m["bytes"] for m in manifest):,} bytes)')

if __name__ == '__main__':
    main()
