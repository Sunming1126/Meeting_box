"""Integration check on the RK3588 or a dedicated staging gateway."""
import argparse
import base64
import concurrent.futures
import json
import secrets
import time
import urllib.error
import urllib.request
import wave
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument('--base', required=True, help='Staging mobile gateway, e.g. http://127.0.0.1:8292')
args = parser.parse_args()
source = Path(__file__).resolve().parents[1] / 'meeting' / 'meeting-fixture.wav'
suffix = secrets.token_hex(4)


def request(route, *, token=None, doc=None, pcm=None, seq=None, expected=None):
    headers = {}
    if token is not None:
        headers['Authorization'] = 'Bearer ' + token
    if pcm is not None:
        headers['X-Sequence'] = str(seq)
        headers['Content-Type'] = 'application/octet-stream'
        data = pcm
    elif doc is not None:
        headers['Content-Type'] = 'application/json'
        data = json.dumps(doc).encode()
    else:
        data = None
    req = urllib.request.Request(args.base + route, data=data, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=30) as response:
            raw = response.read()
            assert expected is None, (route, 'expected error')
            return raw if response.headers.get_content_type() == 'audio/wav' else json.loads(raw)
    except urllib.error.HTTPError as error:
        if error.code != expected:
            raise RuntimeError(f'{route}: {error.code} {error.read().decode()}') from error


assert request('/health')['groups'] is True
names = [f'qa-{suffix}-{i}' for i in range(8)]
display = ['主持人', '成员甲', '成员乙', '成员丙', '成员丁', '成员戊', '未加入', '外部账号']
passwords = [secrets.token_urlsafe(18) for _ in names]
tokens = []
for account, name, password in zip(names, display, passwords):
    info = request('/api/account', doc={'account':account,'password':password,'name':name})
    assert info['created'] is True and info['name'] == name
    tokens.append(info['token'])
host = tokens[0]
organization = request('/api/organizations', token=host, doc={'name': '测试组织'})
code = organization['code']
assert len(code) == 6 and code.isdigit() and organization['limit'] == 6
for member in tokens[1:7]:
    assert request('/api/organizations/join', token=member, doc={'code':code})['id'] == organization['id']
assert request('/api/organizations', token=tokens[7]) is None
request('/api/groups', token=host, doc={'members': names[1:7]}, expected=400)
request('/api/groups', token=host, doc={'members': [names[-1]]}, expected=403)
room = request('/api/groups', token=host, doc={'members':names[1:6], 'title':'六路会议验收'})
path = '/api/groups/' + room['id']
assert [m['account'] for m in room['members'] if m['state']=='present'] == [names[0]]
assert request('/api/groups', token=tokens[1])[0]['invite'] == 'invited'
assert request(path, token=tokens[1])['invite'] == 'invited'
request(path, token=tokens[7], expected=404)
request(path+'/audio?account='+names[0], token=tokens[1], expected=403)
for member in tokens[1:6]:
    assert request(path+'/accept', token=member, doc={})['invite'] == 'present'
assert sum(m['state']=='present' for m in request(path, token=host)['members']) == 6
for member in tokens[:6]:
    request(path+'/mic', token=member, doc={'muted':False})
with wave.open(str(source)) as f:
    pcm = f.readframes(f.getnframes())
audio_seconds = 15
tracks = [pcm[offset*32000:(offset+audio_seconds)*32000] for offset in range(6)]
assert len(set(tracks)) == 6
first_caption = None
start = time.monotonic()
relayed = False
with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
    for i in range(audio_seconds):
        chunks = [track[i*32000:(i+1)*32000] for track in tracks]
        jobs = [pool.submit(request, path+'/chunk', token=member, pcm=chunk, seq=i)
                for member,chunk in zip(tokens[:6],chunks)]
        assert all(job.result()['next_seq'] == i+1 for job in jobs)
        info = request(path+'?cursor=0', token=host)
        expected_frames = {account:chunk for account,chunk in zip(names[1:6],chunks[1:])}
        relayed |= any(base64.b64decode(f['pcm']) == expected_frames.get(f['account']) for f in info['frames'])
        if first_caption is None and info['segments']:
            first_caption = round(time.monotonic() - start, 2)
        time.sleep(max(0, start + i + 1 - time.monotonic()))
assert relayed and first_caption is not None
assert request(path+'/chunk', token=host, pcm=tracks[0][-32000:], seq=audio_seconds-1)['next_seq'] == audio_seconds
request(path+'/end', token=tokens[1], doc={}, expected=403)
assert request(path+'/end', token=host, doc={})['state'] == 'closing'
for member in tokens[:6]:
    request(path+'/seal', token=member, doc={})
deadline = time.monotonic()+280
while time.monotonic() < deadline:
    detail = request(path, token=host)
    if detail['state'] in ('done','error'):
        break
    time.sleep(1)
assert detail['state'] == 'done', detail['error']
assert {segment['account'] for segment in detail['segments']} == set(names[:6])
assert detail['summary']
for speaker, track in zip(names[:6],tracks):
    assert request(path+'/audio?account='+speaker, token=host)[44:] == track
assert request(path+'/audio?account='+names[0], token=tokens[3])[44:] == tracks[0]
assert request('/api/groups', token=tokens[3])[0]['state'] == 'done'
# A second short meeting exercises member removal without affecting the recording assertions.
next_room = request('/api/groups', token=host, doc={'members':[names[1]]})
next_path = '/api/groups/' + next_room['id']
request(next_path+'/accept', token=tokens[1], doc={})
request(next_path+'/remove', token=host, doc={'account':names[1]})
request(next_path, token=tokens[1], expected=404)
request(next_path+'/end', token=host, doc={})
request(next_path+'/seal', token=host, doc={})
print(json.dumps({'members':6,'audio_seconds_each':audio_seconds,
    'first_caption_seconds':first_caption,'segments':len(detail['segments']),
    'voice_relay_pcm_verified':True,'speaker_tracks_match_input':True,'summary':detail['state'],
    'authorization_verification':True}, ensure_ascii=False, indent=2))
