"""Bounded parallel uploads over a loopback-only USB forward."""
import json
import shutil
import threading
import sys
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path('/home/sinz/model-comparison-20261204')
assert str(ROOT) in ('/home/sinz/model-comparison-20261204', '/home/sinz/qwen15-moe-test-20261204', '/home/sinz/qwen25-qwen3-test-20261205')
CHUNK = 16777216
MODELS = {m['id']: m for m in json.loads((ROOT / 'manifest.json').read_text())}
DONE, LOCK = set(), threading.Lock()
TOTAL = sum((m['size']+CHUNK-1)//CHUNK for m in MODELS.values())


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_PUT(self):
        try:
            _, ident, index = self.path.split('/')
            model, index = MODELS[ident], int(index)
            offset = index * CHUNK
            assert 0 <= offset < model['size']
            length = min(CHUNK, model['size']-offset)
            assert int(self.headers.get('Content-Length', '-1')) == length
            target = ROOT / 'models' / model['filename']
            assert target.is_file() and not target.is_symlink()
        except Exception:
            return self.send_error(400)
        self.connection.settimeout(120)
        with target.open('r+b') as f:
            f.seek(offset)
            remaining = length
            while remaining:
                data = self.rfile.read(min(262144, remaining))
                if not data:
                    raise ConnectionError('Incomplete upload')
                f.write(data)
                remaining -= len(data)
        self.send_response(200)
        self.send_header('Content-Length', '2')
        self.end_headers()
        self.wfile.write(b'OK')
        with LOCK:
            DONE.add((ident, index))
            if len(DONE) == TOTAL:
                (ROOT / 'upload-complete.json').write_text(json.dumps(sorted(DONE)))
                threading.Thread(target=self.server.shutdown, daemon=True).start()


if __name__ == '__main__':
    (ROOT / 'models').mkdir(exist_ok=True)
    remaining = 0
    for m in MODELS.values():
        assert Path(m['filename']).name == m['filename']
        target = ROOT / 'models' / m['filename']
        assert not target.is_symlink()
        if not target.exists():
            target.touch()
        assert target.stat().st_size <= m['size']
        remaining += m['size']-target.stat().st_size
    assert shutil.disk_usage(ROOT).free > remaining + 1024**3, 'Keep at least 1GiB free'
    with ThreadingHTTPServer(('127.0.0.1', 8895), Handler) as server:
        print('READY: 2 models, loopback-only USB receiver', flush=True)
        server.serve_forever()
    print('UPLOAD COMPLETE', flush=True)
