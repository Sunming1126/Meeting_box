import concurrent.futures
import hashlib
import json
import pathlib
import time
import requests

ROOT = pathlib.Path(__file__).resolve().parent
DEST = ROOT / 'qwen3.5-2b_w8a8_rk3588.rkllm'
PARTS = ROOT / 'model-download-parts'
URL = 'https://huggingface.co/t-firefly/qwen3.5-2b-rkllm-rk3588/resolve/5d549dda8fb76e35b0b07ae243ef932b20b81708/qwen3.5-2b_w8a8_rk3588.rkllm'
SIZE = 2979493564
SHA256 = 'db51bb3bf432441c9efa21c34d5431a8b32c8d7eea59d28d5ebeef71c65b18ff'
PROXY = {'http': 'http://127.0.0.1:6987', 'https': 'http://127.0.0.1:6987'}
CHUNK = 16 * 1024 * 1024

def fetch(bounds):
    start, end = bounds
    out = PARTS / f'{start:012d}.part'
    if out.exists() and out.stat().st_size == end - start + 1:
        return out
    for attempt in range(5):
        try:
            with requests.get(URL, params={'download': 'true', 'part': str(start)},
                              headers={'Range': f'bytes={start}-{end}'}, proxies=PROXY,
                              stream=True, timeout=(20, 40)) as response:
                response.raise_for_status()
                expected = f'bytes {start}-{end}/{SIZE}'
                if response.status_code != 206 or response.headers.get('Content-Range') != expected:
                    raise RuntimeError(f'Incorrect range: {response.status_code}, {response.headers.get("Content-Range")}')
                with out.open('wb') as stream:
                    for block in response.iter_content(1024 * 1024):
                        stream.write(block)
            if out.stat().st_size != end - start + 1:
                raise RuntimeError('Incomplete download range')
            return out
        except Exception as error:
            if attempt == 4:
                raise
            print(f'Retry range {start}: {type(error).__name__}', flush=True)
            time.sleep(min(2 ** attempt, 8))

PARTS.mkdir(exist_ok=True)
manifest = PARTS / 'manifest.json'
if manifest.exists():
    prefix = json.loads(manifest.read_text())['prefix']
else:
    prefix = DEST.stat().st_size if DEST.exists() else 0
    assert 0 <= prefix <= SIZE
    manifest.write_text(json.dumps({'prefix': prefix, 'size': SIZE, 'sha256': SHA256}))
ranges = [(offset, min(offset + CHUNK, SIZE) - 1) for offset in range(prefix, SIZE, CHUNK)]
completed = prefix
last_report = 0
with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
    pending = {pool.submit(fetch, bounds): bounds for bounds in ranges}
    for job in concurrent.futures.as_completed(pending):
        job.result()
        start, end = pending[job]
        completed += end - start + 1
        if time.monotonic() - last_report > 10 or completed == SIZE:
            print(f'Downloaded {completed / 1e9:.2f}/{SIZE / 1e9:.2f} GB ({completed / SIZE:.1%})', flush=True)
            last_report = time.monotonic()
with DEST.open('r+b' if DEST.exists() else 'w+b') as destination:
    destination.truncate(prefix)
    destination.seek(prefix)
    for start, end in ranges:
        with (PARTS / f'{start:012d}.part').open('rb') as source:
            while block := source.read(4 * 1024 * 1024):
                destination.write(block)
digest = hashlib.sha256()
with DEST.open('rb') as model:
    while block := model.read(8 * 1024 * 1024):
        digest.update(block)
assert DEST.stat().st_size == SIZE and digest.hexdigest() == SHA256, 'Model checksum mismatch'
print(f'VERIFIED SHA256 {digest.hexdigest()}', flush=True)
