"""Build a pinned CPU-only llama.cpp in an isolated box directory."""
from pathlib import Path
import hashlib
import json
import subprocess
import time
import os
import sys

ROOT = Path('/home/sinz/qwen15-moe-test-20261204')
REV = '78ab1ed222410777bc1431254de47f2fae04428f'
source = ROOT/'src'
source.mkdir(exist_ok=True)
archive = ROOT/'llama-source.tar.gz'
with archive.open('rb') as f:
    digest = hashlib.file_digest(f, 'sha256').hexdigest()
if not (source/'CMakeLists.txt').exists():
    with (ROOT/'extract.log').open('w') as log:
        subprocess.run(['tar','-xzf',str(archive),'--strip-components=1','--no-same-owner','--warning=no-timestamp','-C',str(source)],check=True,stdout=log,stderr=subprocess.STDOUT)
# Normalize only this newly extracted source tree; do not change the box clock.
now = time.time()
for path in source.rglob('*'):
    if not path.is_symlink() and path.stat().st_mtime > now + 2:
        os.utime(path,(now,now))
if '--normalize-only' in sys.argv:
    print('Future timestamps normalized in isolated source tree',flush=True)
    sys.exit(0)
started = time.monotonic()
with (ROOT/'build.log').open('w') as log:
    try:
        print('CONFIGURING CPU-only llama.cpp '+REV,flush=True)
        subprocess.run(['cmake','-S',str(source),'-B',str(ROOT/'build'),'-DCMAKE_BUILD_TYPE=Release',
            '-DGGML_NATIVE=ON','-DGGML_CUDA=OFF','-DGGML_VULKAN=OFF','-DGGML_OPENMP=ON',
            '-DLLAMA_BUILD_TESTS=OFF','-DLLAMA_BUILD_SERVER=ON','-DLLAMA_CURL=OFF',
            '-DLLAMA_OPENSSL=OFF','-DGGML_BACKEND_DL=OFF'],check=True,stdout=log,stderr=subprocess.STDOUT)
        print('BUILDING llama-server with four jobs',flush=True)
        subprocess.run(['cmake','--build',str(ROOT/'build'),'--target','llama-server','-j','4'],
            check=True,stdout=log,stderr=subprocess.STDOUT)
    except Exception:
        log.flush()
        print('\n'.join((ROOT/'build.log').read_text().splitlines()[-35:]),flush=True)
        raise
assert (ROOT/'build/bin/llama-server').is_file()
meta = {'revision':REV,'source_sha256':digest,'backend':'CPU only','build_seconds':time.monotonic()-started}
(ROOT/'runtime-provenance.json').write_text(json.dumps(meta,indent=2))
print(json.dumps(meta),flush=True)
