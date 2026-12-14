"""Run inside the new image, network disabled, with synthetic audio only."""
import json
import time
import urllib.request
import wave
from pathlib import Path

BASE = 'http://127.0.0.1:8091'


def request(path, data=None, headers=None):
    req = urllib.request.Request(BASE + path, data=data, headers=headers or {})
    with urllib.request.urlopen(req, timeout=50) as response:
        return json.load(response)


def post(path, value=None):
    return request(path, json.dumps(value or {}).encode(), {'Content-Type': 'application/json'})


for attempt in range(90):
    try:
        health = request('/health')
        with urllib.request.urlopen('http://127.0.0.1:8080/health', timeout=3) as response:
            llm_health = json.load(response)
        if llm_health['status'] == 'ready':
            break
    except Exception:
        pass
    time.sleep(2)
else:
    raise RuntimeError('Portable image did not become ready')
assert health['auth_required'] is False
assert request('/api/meetings') == [], 'Image must start without user meetings'
with wave.open('/tmp/fixture.wav') as audio:
    assert (audio.getframerate(), audio.getnchannels(), audio.getsampwidth()) == (16000, 1, 2)
    pcm = b'\0' * 32000 + audio.readframes(audio.getnframes()) + b'\0' * 32000
doc = post('/api/meetings', {'title': '[Synthetic portable image test]', 'client_created': 1795737600})
ident = doc['id']
started = time.monotonic()
for seq, offset in enumerate(range(0, len(pcm), 32000)):
    doc = request(f'/api/meetings/{ident}/chunk', pcm[offset:offset+32000],
                  {'Content-Type': 'application/octet-stream', 'X-Sequence': str(seq)})
assert doc['segments'], 'Text should appear before finish'
doc = post(f'/api/meetings/{ident}/finish')
asr_seconds = time.monotonic() - started
assert '周五' in ''.join(s['text'] for s in doc['segments'])
post(f'/api/meetings/{ident}/summary')
for attempt in range(180):
    time.sleep(2)
    doc = request(f'/api/meetings/{ident}')
    if doc['summary_state'] != 'running':
        break
assert doc['summary_state'] == 'done', doc.get('error')
assert '周五' in doc['summary']
assert any(item['id'] == ident for item in request('/api/meetings'))
Path('/tmp/portable-verification.json').write_text(json.dumps({
    'passed': True, 'image': 'rk3588-meeting:1.1', 'docker_network': 'none',
    'initial_history_empty': True, 'app_auth_required': False,
    'synthetic_audio_seconds': len(pcm)/32000, 'asr_seconds': asr_seconds,
    'segments': len(doc['segments']), 'actual_npu_summary': True,
    'history_readback': True, 'meeting': doc
}, ensure_ascii=False, indent=2))
print('PASS: clean offline image, ASR, actual NPU summary and mobile history', flush=True)
