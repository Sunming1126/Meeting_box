"""Switch the existing container between the preserved 2B and tested 4B servers."""
import json
from pathlib import Path
import subprocess
import sys
import time
import urllib.request

ROOT = Path('/home/sinz/qwen35-4b-test-20261202')


def health(port=8080):
    with urllib.request.urlopen(f'http://127.0.0.1:{port}/health', timeout=3) as r:
        return json.load(r)


def wait_model(name):
    for _ in range(120):
        try:
            h = health()
            if h['model'] == name:
                return h
        except Exception:
            pass
        time.sleep(1)
    raise RuntimeError('Model failed to become ready: ' + name)


def install(source, gateway):
    subprocess.run(['docker', 'cp', str(source), 'rk3588-meeting:/app/llm/server.py'], check=True)
    subprocess.run(['docker', 'cp', str(gateway), 'rk3588-meeting:/app/gateway.py'], check=True)
    subprocess.run(['docker', 'restart', '-t', '30', 'rk3588-meeting'], check=True)


def main():
    assert len(sys.argv) == 2 and sys.argv[1] in ('2b', '4b')
    selected = sys.argv[1]
    source = ROOT / f'server-{selected}.py'
    assert source.is_file()
    assert not health()['busy']
    subprocess.run(['python3', str(ROOT / 'test_qwen35_4b_on_box_20261202.py'), '--check-idle'], check=True)
    if selected == '4b':
        tested = json.loads((ROOT / '4b.json').read_text())
        assert len(tested['cases']) == 2
        assert all(c['response']['choices'][0]['finish_reason'] == 'stop' for c in tested['cases'])
    gateway_backup = ROOT / 'gateway-2b.py'
    if not gateway_backup.exists():
        assert health()['model'] == 'qwen3.5-2b', 'Capture the original gateway before switching'
        gateway_backup.write_text(subprocess.check_output(['docker', 'exec', 'rk3588-meeting', 'cat', '/app/gateway.py'], text=True))
    gateway = gateway_backup
    if selected == '4b':
        text = gateway_backup.read_text()
        old_list = "['qwen3.5-2b','sensevoice-small']"
        old_check = "obj.get('model')!='qwen3.5-2b'"
        assert old_list in text and old_check in text, 'Review the gateway version before patching'
        text = text.replace(old_list, "['qwen3.5-4b','sensevoice-small']")
        text = text.replace(old_check, "obj.get('model') not in ('qwen3.5-2b','qwen3.5-4b')")
        gateway = ROOT / 'gateway-4b.py'
        gateway.write_text(text)
    try:
        install(source, gateway)
        h = wait_model('qwen3.5-' + selected)
        health(8091)
        key = Path('/home/sinz/meeting-docker/api_key').read_text().strip()
        req = urllib.request.Request('http://127.0.0.1:8100/v1/models', headers={'Authorization': 'Bearer ' + key})
        with urllib.request.urlopen(req, timeout=10) as r:
            ids = [m['id'] for m in json.load(r)['data']]
        assert h['model'] in ids, 'Gateway must advertise the active model'
        (ROOT / 'active-api-models.json').write_text(json.dumps(ids, indent=2))
        payload = {'model': h['model'], 'messages': [{'role': 'user', 'content': '只回复：测试通过'}],
                   'temperature': 0, 'enable_thinking': False, 'max_tokens': 32}
        req = urllib.request.Request('http://127.0.0.1:8100/v1/chat/completions', json.dumps(payload).encode(),
            {'Authorization': 'Bearer ' + key, 'Content-Type': 'application/json'})
        with urllib.request.urlopen(req, timeout=90) as r:
            chat = json.load(r)
        assert chat['model'] == h['model'] and chat['choices'][0]['message']['content'].strip()
        (ROOT / 'active-api-chat.json').write_text(json.dumps(chat, ensure_ascii=False, indent=2))
        (ROOT / 'active-model.json').write_text(json.dumps(h, indent=2))
        print(json.dumps(h, ensure_ascii=False), flush=True)
    except Exception:
        install(ROOT / 'server-2b.py', gateway_backup)
        print('ROLLED BACK ' + json.dumps(wait_model('qwen3.5-2b')), flush=True)
        raise


if __name__ == '__main__':
    main()
