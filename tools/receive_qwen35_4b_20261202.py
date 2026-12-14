"""Single-use loopback-only USB upload receiver for one exact model file."""
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

TARGET = Path('/home/sinz/rkllm-qwen35/models/qwen3.5-4b_w8a8_rk3588.rkllm')
SIZE = 5578247044


class Handler(BaseHTTPRequestHandler):
    def do_PUT(self):
        if self.path != '/model4b':
            return self.send_error(404)
        offset = int(self.headers.get('X-Offset', '-1'))
        length = int(self.headers.get('Content-Length', '-1'))
        if TARGET.is_symlink() or not TARGET.is_file() or TARGET.stat().st_size != offset or length != SIZE-offset:
            return self.send_error(409, 'Unexpected offset or length')
        self.connection.settimeout(120)
        remaining = length
        with TARGET.open('ab') as f:
            while remaining:
                chunk = self.rfile.read(min(1024*1024, remaining))
                if not chunk:
                    raise ConnectionError('Upload interrupted; partial file retained')
                f.write(chunk)
                remaining -= len(chunk)
        self.send_response(200)
        self.send_header('Content-Length', '2')
        self.end_headers()
        self.wfile.write(b'OK')


if __name__ == '__main__':
    with HTTPServer(('127.0.0.1', 8894), Handler) as server:
        print('READY offset=' + str(TARGET.stat().st_size), flush=True)
        server.handle_request()
