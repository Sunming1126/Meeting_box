"""Isolated NPU test, with automatic restoration of the existing container."""
import hashlib
import json
import sqlite3
import subprocess
import sys
import time
import urllib.request
import wave
from pathlib import Path

MODEL = Path('/home/sinz/rkllm-qwen35/models/qwen3.5-4b_w8a8_rk3588.rkllm')
EXPECTED = 'b85fa61156f5e3019291acffa4039644cb56048c86b35b99cbd32d3253203968'
OUT = Path('/home/sinz/qwen35-4b-test-20261202')


def run(*args, **kw):
    return subprocess.run(args, check=True, text=True, **kw)


def get_health(port):
    with urllib.request.urlopen(f'http://127.0.0.1:{port}/health', timeout=3) as r:
        return json.load(r)


def main():
    OUT.mkdir(exist_ok=True)
    assert not get_health(8080)['busy']
    db = sqlite3.connect('file:/home/sinz/meeting-app/data/mobile/accounts.sqlite3?mode=ro', uri=True)
    if db.execute("SELECT 1 FROM sqlite_master WHERE name='group_rooms'").fetchone():
        assert not db.execute("SELECT 1 FROM group_rooms WHERE state IN ('active','closing','finishing')").fetchone(), 'Group meeting in progress'
    db.close()
    for p in Path('/home/sinz/meeting-app/data').glob('*.json'):
        doc = json.loads(p.read_text())
        assert doc.get('state') != 'recording' and doc.get('summary_state') != 'running', 'Meeting in progress'
    if '--check-idle' in sys.argv:
        print('IDLE: no active group/room meeting or summary', flush=True)
        return
    assert get_health(8080)['model'] == 'qwen3.5-2b', 'Isolated test must start from the original 2B service'
    assert MODEL.stat().st_size == 5578247044
    digest = hashlib.file_digest(MODEL.open('rb'), 'sha256').hexdigest()
    assert digest == EXPECTED, digest
    source = subprocess.check_output(['docker', 'exec', 'rk3588-meeting', 'cat', '/app/llm/server.py'], text=True)
    assert source.count('qwen3.5-2b') >= 2
    backup = OUT / 'server-2b.py'
    assert not backup.exists() or backup.read_text() == source, 'Preserve the existing 2B backup'
    backup.write_text(source)
    (OUT / 'server-4b.py').write_text(source.replace('qwen3.5-2b', 'qwen3.5-4b').replace('Qwen3.5-2B', 'Qwen3.5-4B'))
    meeting_source = subprocess.check_output(['docker', 'exec', 'rk3588-meeting', 'cat', '/app/meeting/server.py'], text=True)
    (OUT / 'meeting-test.py').write_text(meeting_source.replace('127.0.0.1:8080', '127.0.0.1:8180').replace('8090', '8290'))
    (OUT / 'empty-data').mkdir(exist_ok=True)
    assert not subprocess.check_output(['docker', 'ps', '-aq', '--filter', 'name=^qwen35-4b-test$'], text=True).strip()
    run('python3', str(Path(__file__).resolve()), '--check-idle')
    stopped = False
    try:
        run('docker', 'stop', '-t', '30', 'rk3588-meeting')
        stopped = True
        run('docker', 'run', '-d', '--name', 'qwen35-4b-test', '--network', 'host',
            '--device', '/dev/dri:/dev/dri', '--security-opt', 'no-new-privileges:true',
            '--log-opt', 'max-size=5m', '-e', 'PORT=8180', '-e', 'RKLLM_CONTEXT=2048',
            '-v', str(MODEL.parent)+':/app/llm/models:ro',
            '-v', str(OUT / 'server-4b.py')+':/app/llm/server.py:ro',
            '-v', '/home/sinz/meeting-app/models:/app/meeting/models:ro',
            '-v', str(OUT / 'empty-data')+':/app/meeting/data',
            '-v', str(OUT / 'meeting-test.py')+':/app/meeting/server.py:ro',
            '--entrypoint', '/opt/venv/bin/python', 'rk3588-meeting:1.0', '/app/llm/server.py')
        ready = False
        for _ in range(120):
            try:
                health = get_health(8180)
                ready = True
                print(json.dumps(health), flush=True)
                break
            except Exception:
                state = subprocess.check_output(['docker', 'inspect', '-f', '{{.State.Running}}', 'qwen35-4b-test'], text=True).strip()
                if state != 'true':
                    raise RuntimeError('4B container exited; see log')
                time.sleep(1)
        assert ready, '4B initialization timed out'
        run('docker', 'exec', '-d', 'qwen35-4b-test', '/opt/venv/bin/python', '/app/meeting/server.py')
        for attempt in range(60):
            try:
                get_health(8290)
                break
            except Exception:
                if attempt == 59:
                    raise
                time.sleep(1)
        with wave.open('/tmp/qwen35-meeting-fixture.wav', 'rb') as f:
            assert f.getframerate() == 16000 and f.getnchannels() == 1 and f.getsampwidth() == 2
            pcm = f.readframes(f.getnframes())
        req = urllib.request.Request('http://127.0.0.1:8290/internal/transcribe', pcm,
                                     {'Content-Type': 'application/octet-stream'})
        with urllib.request.urlopen(req, timeout=90) as r:
            asr = json.load(r)
        assert asr.get('text'), 'ASR returned no text'
        (OUT / 'asr.json').write_text(json.dumps(asr, ensure_ascii=False, indent=2))
        run('python3', '/tmp/compare_qwen35_20261202.py', '--port', '8180', '--output', str(OUT / '4b.json'))
    finally:
        with (OUT / '4b-container.log').open('w') as f:
            subprocess.run(['docker', 'logs', 'qwen35-4b-test'], stdout=f, stderr=subprocess.STDOUT)
        subprocess.run(['docker', 'stop', '-t', '30', 'qwen35-4b-test'])
        subprocess.run(['docker', 'rm', 'qwen35-4b-test'])
        if stopped:
            run('docker', 'start', 'rk3588-meeting')
            restored = False
            for _ in range(120):
                try:
                    h = get_health(8080)
                    assert h['model'] == 'qwen3.5-2b'
                    restored = True
                    (OUT / 'restored-health.json').write_text(json.dumps(h, indent=2))
                    print('RESTORED ' + json.dumps(h), flush=True)
                    break
                except Exception:
                    time.sleep(1)
            assert restored, '2B restoration needs attention'


if __name__ == '__main__':
    main()
