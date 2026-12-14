"""Loopback-only, exact-file, bounded parallel USB upload receiver."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import threading

TARGET = Path('/home/sinz/rkllm-qwen35/models/qwen3.5-4b_w8a8_rk3588.rkllm')
SIZE, CHUNK = 5578247044, 16777216
COUNT = (SIZE + CHUNK - 1) // CHUNK
DONE, LOCK = set(), threading.Lock()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_PUT(self):
        try:
            assert self.path.startswith('/model4b/')
            index = int(self.path.rsplit('/', 1)[1])
            assert 0 <= index < COUNT
            offset = index * CHUNK
            length = min(CHUNK, SIZE-offset)
            assert int(self.headers.get('Content-Length', '-1')) == length
            assert TARGET.is_file() and not TARGET.is_symlink()
        except Exception:
            return self.send_error(400)
        self.connection.settimeout(120)
        with TARGET.open('r+b') as f:
            f.seek(offset)
            remaining = length
            while remaining:
                chunk = self.rfile.read(min(262144, remaining))
                if not chunk:
                    raise ConnectionError('Incomplete chunk')
                f.write(chunk)
                remaining -= len(chunk)
        self.send_response(200)
        self.send_header('Content-Length', '2')
        self.end_headers()
        self.wfile.write(b'OK')
        with LOCK:
            DONE.add(index)
            if len(DONE) == COUNT:
                threading.Thread(target=self.server.shutdown, daemon=True).start()


if __name__ == '__main__':
    assert TARGET.is_file() and not TARGET.is_symlink()
    with ThreadingHTTPServer(('127.0.0.1', 8895), Handler) as server:
        print('READY parallel receiver', flush=True)
        server.serve_forever()
    print('ALL CHUNKS RECEIVED', flush=True)
