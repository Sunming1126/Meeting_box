"""Loopback-only, exact-file, bounded parallel USB upload receiver. Usage: python3 receive_model_parallel_20261214.py <target> <size> [port]"""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import sys
import threading

TARGET = Path(sys.argv[1])
SIZE = int(sys.argv[2])
PORT = int(sys.argv[3]) if len(sys.argv) > 3 else 8895
CHUNK = 16777216
COUNT = (SIZE + CHUNK - 1) // CHUNK
DONE, LOCK = set(), threading.Lock()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_PUT(self):
        try:
            assert self.path.startswith('/model/')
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
    assert TARGET.stat().st_size == SIZE
    with ThreadingHTTPServer(('127.0.0.1', PORT), Handler) as server:
        print('READY parallel receiver', flush=True)
        server.serve_forever()
    print('ALL CHUNKS RECEIVED', flush=True)