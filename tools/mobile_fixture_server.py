"""Serve synthetic test audio only to the local Android emulator."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import wave
import subprocess
import os

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / 'tests/mobile'
OUTPUT.mkdir(exist_ok=True)
ADB = str(Path.home() / 'AppData/Local/Android/Sdk/platform-tools/adb.exe')
DEVICE = os.environ.get('MEETING_TEST_DEVICE', 'emulator-5556')

with wave.open(str(Path(__file__).resolve().parents[1] / 'tests/meeting/meeting-fixture.wav')) as audio:
    assert (audio.getframerate(), audio.getnchannels(), audio.getsampwidth()) == (16000, 1, 2)
    PCM = b'\0' * 32000 + audio.readframes(audio.getnframes()) + b'\0' * 32000


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        if self.path not in ('/report', '/screenshot', '/background', '/resume'):
            self.send_error(404)
            return
        size = int(self.headers.get('Content-Length', '0'))
        if size > 10000000:
            self.send_error(413)
            return
        body = self.rfile.read(size)
        if self.path in ('/report', '/screenshot'):
            name = 'mobile-verification.json' if self.path == '/report' else 'meeting-summary.png'
            (OUTPUT / name).write_bytes(body)
        else:
            action = ['input', 'keyevent', '3'] if self.path == '/background' else ['am', 'start', '-n', 'cn.localmeeting.meeting_mobile/.MainActivity']
            subprocess.run([ADB, '-s', DEVICE, 'shell', *action], check=True, capture_output=True)
        self.send_response(200)
        self.send_header('Content-Length', '2')
        self.end_headers()
        self.wfile.write(b'{}')

    def do_GET(self):
        if self.path != '/fixture':
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header('Content-Length', str(len(PCM)))
        self.end_headers()
        self.wfile.write(PCM)
    def log_message(self, *_):
        pass


print('Synthetic fixture server ready on loopback 8092', flush=True)
ThreadingHTTPServer(('127.0.0.1', 8092), Handler).serve_forever()
