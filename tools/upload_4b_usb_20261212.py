"""Upload the verified local 4B weight via bounded parallel loopback USB HTTP."""
import concurrent.futures
import hashlib
from pathlib import Path
import time
import urllib.request

PATH=Path(__file__).resolve().parents[1]/'downloads/qwen35-4b/qwen3.5-4b_w8a8_rk3588.rkllm'
SIZE=5578247044
CHUNK=16777216
assert PATH.stat().st_size==SIZE
with PATH.open('rb') as f:
    assert hashlib.file_digest(f,'sha256').hexdigest()=='b85fa61156f5e3019291acffa4039644cb56048c86b35b99cbd32d3253203968'
start=time.monotonic()
def upload(index):
    with PATH.open('rb') as f:
        f.seek(index*CHUNK);data=f.read(min(CHUNK,SIZE-index*CHUNK))
    for attempt in range(4):
        try:
            request=urllib.request.Request(f'http://127.0.0.1:8895/model4b/{index}',data,method='PUT')
            with urllib.request.urlopen(request,timeout=180) as response:
                assert response.status==200
            return index
        except Exception:
            if attempt==3:raise
            time.sleep(1)
count=(SIZE+CHUNK-1)//CHUNK
with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
    for done,_ in enumerate(pool.map(upload,range(count)),1):
        if done%20==0 or done==count:print(f'{done}/{count} chunks; {time.monotonic()-start:.1f}s',flush=True)
print('UPLOAD COMPLETE',flush=True)
