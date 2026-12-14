"""Upload a verified local weight via bounded parallel loopback USB HTTP. Usage: python upload_model_parallel_20261214.py <local_file> <sha256> [port]"""
import concurrent.futures
import hashlib
from pathlib import Path
import sys
import time
import urllib.request

PATH = Path(sys.argv[1])
SHA = sys.argv[2]
PORT = sys.argv[3] if len(sys.argv) > 3 else '8895'
SIZE = PATH.stat().st_size
CHUNK = 16777216
with PATH.open('rb') as f:
    assert hashlib.file_digest(f, 'sha256').hexdigest() == SHA, 'local sha mismatch'
start = time.monotonic()


def upload(index):
    with PATH.open('rb') as f:
        f.seek(index*CHUNK)
        data = f.read(min(CHUNK, SIZE-index*CHUNK))
    for attempt in range(4):
        try:
            request = urllib.request.Request(f'http://127.0.0.1:{PORT}/model/{index}', data, method='PUT')
            with urllib.request.urlopen(request, timeout=180) as response:
                assert response.status == 200
            return index
        except Exception:
            if attempt == 3:
                raise
            time.sleep(1)


count = (SIZE+CHUNK-1)//CHUNK
with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
    for done, _ in enumerate(pool.map(upload, range(count)), 1):
        if done % 20 == 0 or done == count:
            print(f'{done}/{count} chunks; {time.monotonic()-start:.1f}s', flush=True)
print('UPLOAD COMPLETE', flush=True)