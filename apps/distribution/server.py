"""Public, read-only LAN installer. Serves only an explicit release allowlist."""
import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import re
from urllib.parse import urlsplit


class InstallerHandler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def log_message(self, *_):
        pass

    def respond(self, status, data, content_type='application/json; charset=utf-8'):
        self.send_response(status)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.end_headers()
        if self.command != 'HEAD':
            self.wfile.write(data)

    def serve(self):
        path = urlsplit(self.path).path
        if path == '/health':
            return self.respond(200, b'{"status":"ready","service":"meeting-installer"}')
        routes = {'/': ('index.html', 'text/html; charset=utf-8'),
                  '/app': ('index.html', 'text/html; charset=utf-8'),
                  '/app/': ('index.html', 'text/html; charset=utf-8'),
                  '/release.json': ('release.json', 'application/json; charset=utf-8'),
                  '/qr.png': ('qr.png', 'image/png'),
                  '/app.apk': ('app.apk', 'application/vnd.android.package-archive')}
        if path not in routes:
            return self.respond(404, b'{"error":"Not found"}')
        filename, content_type = routes[path]
        target = self.server.root / filename
        if not target.is_file() or target.is_symlink():
            return self.respond(404, b'{"error":"Release unavailable"}')
        size = target.stat().st_size
        start, end, status = 0, size-1, 200
        etag = '"'+self.server.release['sha256']+'"' if filename == 'app.apk' else None
        range_header = self.headers.get('Range') if filename == 'app.apk' else None
        if range_header and self.headers.get('If-Range', etag) == etag:
            match = re.fullmatch(r'bytes=(\d*)-(\d*)', range_header)
            invalid = not match or not any(match.groups())
            if not invalid:
                first, last = match.groups()
                if first:
                    start = int(first)
                    end = min(int(last), size-1) if last else size-1
                else:
                    start = max(0, size-int(last))
                invalid = start >= size or start > end or (not first and int(last) == 0)
            if invalid:
                self.send_response(416)
                self.send_header('Content-Range', f'bytes */{size}')
                self.send_header('Content-Length', '0')
                self.end_headers()
                return
            status = 206
        self.send_response(status)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(end-start+1))
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Cache-Control', 'no-cache' if filename == 'app.apk' else 'no-store')
        if filename == 'app.apk':
            self.send_header('Accept-Ranges', 'bytes')
            self.send_header('ETag', etag)
            self.send_header('Content-Disposition', 'attachment; filename="BoxMeeting-'+self.server.release['version']+'-arm64.apk"')
        if status == 206:
            self.send_header('Content-Range', f'bytes {start}-{end}/{size}')
        self.end_headers()
        if self.command == 'HEAD':
            return
        with target.open('rb') as source:
            source.seek(start)
            remaining = end-start+1
            while remaining:
                block = source.read(min(256*1024, remaining))
                if not block:
                    break
                self.wfile.write(block)
                remaining -= len(block)

    def do_GET(self):
        try:
            self.serve()
        except (BrokenPipeError, ConnectionResetError):
            pass

    do_HEAD = do_GET


def create_server(root, host='0.0.0.0', port=8093):
    root = Path(root).resolve()
    release = json.loads((root/'release.json').read_text(encoding='utf-8'))
    assert re.fullmatch(r'[0-9a-f]{64}', release['sha256'])
    assert re.fullmatch(r'[0-9]+(?:\.[0-9]+)*', release['version'])
    assert (root/'app.apk').stat().st_size == release['bytes'], 'APK size mismatch'
    server = ThreadingHTTPServer((host, port), InstallerHandler)
    server.daemon_threads = True
    server.root, server.release = root, release
    return server


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--root', required=True)
    parser.add_argument('--host', default='0.0.0.0')
    parser.add_argument('--port', type=int, default=8093)
    args = parser.parse_args()
    with create_server(args.root, args.host, args.port) as server:
        print('Installer ready', server.server_address, flush=True)
        server.serve_forever()
