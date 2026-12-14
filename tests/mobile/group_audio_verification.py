"""Local gateway tests. --serve starts a fixture for the Android integration test."""
import argparse
import base64
import contextlib
import json
import secrets
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'apps' / 'meeting'))
import mobile_gateway
from group_meetings import Groups


class FixtureAsr(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def do_GET(self):
        self.reply({'status': 'ready'})

    def do_POST(self):
        self.rfile.read(int(self.headers['Content-Length']))
        self.reply({'segments': [{'start': 0, 'end': .7, 'text': '测试转写'}]})

    def reply(self, data):
        raw = json.dumps(data).encode()
        self.send_response(200)
        self.send_header('Content-Length', str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


@contextlib.contextmanager
def gateway(port=0):
    with tempfile.TemporaryDirectory() as root, ThreadingHTTPServer(('127.0.0.1', 0), FixtureAsr) as asr:
        threading.Thread(target=asr.serve_forever, daemon=True).start()
        mobile_gateway.DATA = Path(root) / 'data'
        mobile_gateway.UPSTREAM = f'http://127.0.0.1:{asr.server_port}'
        mobile_gateway.initialize()
        mobile_gateway.groups = Groups(mobile_gateway.DATA, mobile_gateway.database, mobile_gateway.UPSTREAM)
        with ThreadingHTTPServer(('127.0.0.1', port), mobile_gateway.Handler) as server:
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                yield f'http://127.0.0.1:{server.server_port}'
            finally:
                server.shutdown()
                asr.shutdown()


class LiveAudioTest(unittest.TestCase):
    def test_live_relay_archive_retry_and_reconnect(self):
        from websocket import (ABNF, WebSocketBadStatusException, WebSocketConnectionClosedException,
                               WebSocketTimeoutException, create_connection)
        with gateway() as base, contextlib.ExitStack() as resources:
            def call(path, *, token=None, data=None, pcm=None, archive=False, seq=0):
                headers = {}
                if token:
                    headers['Authorization'] = 'Bearer ' + token
                body = pcm
                if pcm is not None:
                    headers['X-Sequence'] = str(seq)
                    if archive:
                        headers['X-Archive-Only'] = '1'
                if data is not None:
                    body = json.dumps(data).encode()
                    headers['Content-Type'] = 'application/json'
                with urllib.request.urlopen(urllib.request.Request(base+path, data=body, headers=headers),
                                            timeout=4) as response:
                    return response.read() if response.headers.get_content_type() == 'audio/wav' else json.load(response)

            password = secrets.token_urlsafe(18)
            host, guest = [call('/api/account', data={'account':n,'password':password})['token']
                           for n in ('host', 'guest')]
            org = call('/api/organizations', token=host, data={'name':'测试组织'})
            call('/api/organizations/join', token=guest, data={'code':org['code']})
            ident = call('/api/groups', token=host, data={'members':['guest']})['id']
            route = '/api/groups/'+ident

            def connect(token=None):
                ws = create_connection(base.replace('http://','ws://')+route+'/live',
                                       header={'Authorization': 'Bearer '+token} if token else {},
                                       suppress_origin=True, timeout=1)
                resources.callback(ws.close, timeout=.2)
                return ws

            for token, status in ((None, 401), (guest, 403)):
                with self.assertRaises(WebSocketBadStatusException) as rejected:
                    connect(token)
                self.assertEqual(rejected.exception.status_code, status)
            call(route+'/accept', token=guest, data={})
            sender, receiver = connect(host), connect(guest)
            pcm = b'\x12\x34' * 800
            prefix = b'\x00\x04host'
            start = time.monotonic()
            sender.send(pcm, ABNF.OPCODE_BINARY)
            self.assertEqual(receiver.recv(), prefix+pcm)
            print(f'Loopback send-to-receive {(time.monotonic()-start)*1000:.2f} ms (excludes capture/playback)')
            sender.settimeout(.12)
            with self.assertRaises(WebSocketTimeoutException):
                sender.recv()
            archive = pcm * 20
            for _ in range(2):
                self.assertEqual(call(route+'/chunk', token=host, pcm=archive, archive=True), {'next_seq':1})
            self.assertEqual(call(route+'/audio?account=host', token=guest)[44:], archive)
            legacy = call(route+'?cursor=0', token=guest)['frames']
            self.assertEqual(base64.b64decode(legacy[0]['pcm']), archive)
            receiver.settimeout(.15)
            with self.assertRaises(WebSocketTimeoutException):
                receiver.recv()
            receiver.close(timeout=.2)
            receiver = connect(guest)
            sender.send(pcm, ABNF.OPCODE_BINARY)
            self.assertEqual(receiver.recv(), prefix+pcm)
            sender.close(timeout=.2)
            time.sleep(1.3)
            self.assertEqual(call(route+'/chunk', token=host, pcm=pcm, archive=True, seq=1), {'next_seq':2})
            self.assertEqual(receiver.recv(), prefix+pcm)
            sender = connect(host)

            # A 1.2 client sends HTTP chunks and can still be heard by a 1.3 client.
            call(route+'/chunk', token=guest, pcm=pcm)
            sender.settimeout(1)
            self.assertEqual(sender.recv(), b'\x00\x05guest'+pcm)
            call(route+'/remove', token=host, data={'account':'guest'})
            receiver.settimeout(.4)
            with self.assertRaises(WebSocketConnectionClosedException):
                receiver.recv()


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--serve', type=int)
    args = parser.parse_args()
    if args.serve:
        with gateway(args.serve) as base:
            print(base, flush=True)
            threading.Event().wait()
    else:
        unittest.main(argv=[sys.argv[0]])
