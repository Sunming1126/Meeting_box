"""Verify installer boundaries and APK resume semantics with a small fixture."""
import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

spec = importlib.util.spec_from_file_location('installer', Path(__file__).resolve().parents[1]/'apps/distribution/server.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class InstallerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        root = Path(cls.temp.name)
        cls.data = bytes(range(256))*8
        (root/'app.apk').write_bytes(cls.data)
        (root/'index.html').write_text('<h1>Download</h1>')
        (root/'qr.png').write_bytes(b'png')
        (root/'release.json').write_text(json.dumps(dict(version='1.6.0', bytes=len(cls.data), sha256=hashlib.sha256(cls.data).hexdigest())))
        (root/'secret.txt').write_text('PRIVATE')
        cls.server = module.create_server(root, '127.0.0.1', 0)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.url = 'http://127.0.0.1:'+str(cls.server.server_port)

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown(); cls.server.server_close(); cls.thread.join(); cls.temp.cleanup()

    def get(self, path, **kwargs):
        return urllib.request.urlopen(urllib.request.Request(self.url+path, **kwargs), timeout=5)

    def test_full_apk_and_head(self):
        with self.get('/app.apk') as response:
            self.assertEqual(response.read(), self.data)
            self.assertIn('application/vnd.android.package-archive', response.headers['Content-Type'])
            self.assertIn('attachment', response.headers['Content-Disposition'])
        with self.get('/app.apk', method='HEAD') as response:
            self.assertEqual(int(response.headers['Content-Length']), len(self.data))
            self.assertEqual(response.read(), b'')

    def test_resume_and_suffix(self):
        for value, expected in [('bytes=100-199', self.data[100:200]), ('bytes=2000-', self.data[2000:]), ('bytes=-20', self.data[-20:])]:
            with self.get('/app.apk', headers={'Range':value}) as response:
                self.assertEqual(response.status, 206)
                self.assertEqual(response.read(), expected)
        with self.get('/app.apk', headers={'Range':'bytes=100-', 'If-Range':'"old-release"'}) as response:
            self.assertEqual(response.status, 200)
            self.assertEqual(response.read(), self.data)

    def test_reject_invalid_ranges(self):
        for value in ['bytes=9000-', 'bytes=200-100', 'bytes=-0', 'bytes=0-1,3-4']:
            with self.assertRaises(urllib.error.HTTPError) as error:
                self.get('/app.apk', headers={'Range':value})
            self.assertEqual(error.exception.code, 416)

    def test_allowlist_and_public_page(self):
        with self.get('/') as response:
            self.assertIn(b'Download', response.read())
        for path in ['/secret.txt', '/../secret.txt', '/%2e%2e/secret.txt', '/server.py', '/data/mobile/accounts.sqlite3']:
            with self.assertRaises(urllib.error.HTTPError) as error:
                self.get(path)
            self.assertEqual(error.exception.code, 404)


if __name__ == '__main__':
    unittest.main()
