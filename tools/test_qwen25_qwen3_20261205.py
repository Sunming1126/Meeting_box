"""Isolated NPU comparisons; deliberately keep production 4B stopped per user."""
import ast
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import time
import urllib.request
import wave

ROOT = Path('/home/sinz/qwen25-qwen3-test-20261205')
NAME = 'rk3588-model-bench'


def run(*args, **kw):
    return subprocess.run(args, check=True, text=True, **kw)


def health(port):
    with urllib.request.urlopen(f'http://127.0.0.1:{port}/health', timeout=3) as r:
        return json.load(r)


def ready(port):
    for _ in range(120):
        try:
            return health(port)
        except Exception:
            running = subprocess.check_output(['docker', 'inspect', '-f', '{{.State.Running}}', NAME], text=True).strip()
            if running != 'true':
                raise RuntimeError('Test container exited')
            time.sleep(1)
    raise RuntimeError('Initialization timed out')


DEEPSEEK_FORMAT = '''def format_messages(messages, thinking=False):
    if not isinstance(messages, list) or not messages:
        raise ValueError('Empty messages')
    if messages[-1].get('role') != 'user' or any(m.get('role') not in ('system', 'user') for m in messages):
        raise ValueError('This test adapter accepts only one-turn instructions and transcript')
    # DeepSeek recommends putting instructions in the user message.
    text = '\\n\\n'.join(m['content'] for m in messages)
    return '<｜begin▁of▁sentence｜><｜User｜>' + text + '<｜Assistant｜><think>\\n'

'''


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--only', choices=['qwen253b', 'qwen317b'])
    parser.add_argument('--temperature', type=float, default=0)
    parser.add_argument('--max-tokens', type=int)
    parser.add_argument('--tag', default='result')
    args = parser.parse_args()
    assert args.tag.replace('-', '').isalnum()
    assert subprocess.check_output(['docker', 'inspect', '-f', '{{.State.Running}}', 'rk3588-meeting'], text=True).strip() == 'false', 'Keep production stopped as requested'
    assert not subprocess.check_output(['docker', 'ps', '-aq', '--filter', 'name=^'+NAME+'$'], text=True).strip()
    models = json.loads((ROOT/'manifest.json').read_text())
    if args.only:
        models = [m for m in models if m['id'] == args.only]
    for m in models:
        path = ROOT/'models'/m['filename']
        assert path.stat().st_size == m['size']
        with path.open('rb') as f:
            assert hashlib.file_digest(f, 'sha256').hexdigest() == m['sha256']
        print('VERIFIED '+m['id'], flush=True)
    run('docker', 'cp', 'rk3588-meeting:/app/llm/server.py', str(ROOT/'server-base.py'))
    run('docker', 'cp', 'rk3588-meeting:/app/meeting/server.py', str(ROOT/'meeting-base.py'))
    run('docker', 'cp', 'rk3588-meeting:/app/llm/lib/librkllmrt.so', str(ROOT/'librkllmrt.so'))
    bridge = Path('/home/sinz/rkllm-qwen35/bridge.cpp').read_text()
    assert 'param.skip_special_token = true;' in bridge
    (ROOT/'bridge-deepseek.cpp').write_text(bridge.replace('param.skip_special_token = true;', 'param.skip_special_token = false;'))
    run('g++', '-std=c++17', '-O2', '-shared', '-fPIC', '-I/home/sinz/rkllm-qwen35',
        '-L'+str(ROOT), '-Wl,-rpath,/app/llm/lib', str(ROOT/'bridge-deepseek.cpp'), '-lrkllmrt',
        '-o', str(ROOT/'libchatbridge-deepseek.so'))
    status = {'production_remains_stopped': True, 'models': {}}
    for m in models:
        folder = ROOT/m['id']
        folder.mkdir(exist_ok=True)
        (folder/'data').mkdir(exist_ok=True)
        source = (ROOT/'server-base.py').read_text()
        assert "MODEL_NAME = 'qwen3.5-2b'" in source
        source = source.replace("MODEL_NAME = 'qwen3.5-2b'", 'MODEL_NAME = '+repr(m['name']))
        source = source.replace('models/qwen3.5-2b_w8a8_rk3588.rkllm', 'models/'+m['filename'])
        source = source.replace('READY: Qwen3.5-2B', 'READY: '+m['name'])
        source = source.replace('if not 1 <= limit <= 1024:', 'if not 1 <= limit <= 1536:')
        if m['id'] == 'deepseek15':
            start, end = source.index('def format_messages('), source.index('def initialize(')
            source = source[:start]+DEEPSEEK_FORMAT+source[end:]
        if m['id'] == 'qwen253b':
            suffix = r"    prompt += '<think>\n' if thinking else '<think>\n\n</think>\n\n'"
            assert suffix in source
            source = source.replace(suffix, '    # Qwen2.5 official ChatML: no thinking prefix.')
        ast.parse(source)
        (folder/'server.py').write_text(source)
        meeting = (ROOT/'meeting-base.py').read_text().replace('127.0.0.1:8080', '127.0.0.1:8180').replace('8090', '8290')
        (folder/'meeting.py').write_text(meeting)
        command = ['docker', 'run', '-d', '--name', NAME, '--network', 'host',
            '--device', '/dev/dri:/dev/dri', '--security-opt', 'no-new-privileges:true',
            '--log-opt', 'max-size=5m', '-e', 'PORT=8180', '-e', 'RKLLM_CONTEXT=2048',
            '-v', str(ROOT/'models')+':/app/llm/models:ro',
            '-v', str(folder/'server.py')+':/app/llm/server.py:ro',
            '-v', '/home/sinz/meeting-app/models:/app/meeting/models:ro',
            '-v', str(folder/'data')+':/app/meeting/data',
            '-v', str(folder/'meeting.py')+':/app/meeting/server.py:ro']
        if m['id'] == 'deepseek15':
            command += ['-v', str(ROOT/'libchatbridge-deepseek.so')+':/app/llm/lib/libchatbridge.so:ro']
        command += ['--entrypoint', '/opt/venv/bin/python', 'rk3588-meeting:1.0', '/app/llm/server.py']
        try:
            run(*command)
            print('READY '+json.dumps(ready(8180)), flush=True)
            run('docker', 'exec', '-d', NAME, '/opt/venv/bin/python', '/app/meeting/server.py')
            ready(8290)
            with wave.open(str(ROOT/'meeting-fixture.wav'), 'rb') as f:
                assert f.getframerate() == 16000 and f.getnchannels() == 1 and f.getsampwidth() == 2
                pcm = f.readframes(f.getnframes())
            req = urllib.request.Request('http://127.0.0.1:8290/internal/transcribe', pcm,
                                         {'Content-Type': 'application/octet-stream'})
            with urllib.request.urlopen(req, timeout=90) as r:
                asr = json.load(r)
            assert asr.get('text')
            (folder/'asr.json').write_text(json.dumps(asr, ensure_ascii=False, indent=2))
            benchmark = ['python3', str(ROOT/'benchmark_small_models_20261204.py'), '--model', m['id'],
                '--output', str(folder/(args.tag+'.json')), '--temperature', str(args.temperature)]
            if args.max_tokens:
                benchmark += ['--max-tokens', str(args.max_tokens)]
            run(*benchmark)
            status['models'][m['id']] = {'status': 'completed'}
        except Exception as error:
            status['models'][m['id']] = {'status': 'error', 'error': str(error)}
            print('TEST ERROR '+m['id']+': '+str(error), flush=True)
        finally:
            log_name = 'container.log' if args.tag == 'result' else 'container-'+args.tag+'.log'
            with (folder/log_name).open('w') as f:
                subprocess.run(['docker', 'logs', NAME], stdout=f, stderr=subprocess.STDOUT)
            subprocess.run(['docker', 'stop', '-t', '30', NAME])
            subprocess.run(['docker', 'rm', NAME])
            (ROOT/('status-'+args.tag+'.json')).write_text(json.dumps(status, ensure_ascii=False, indent=2))
    assert subprocess.check_output(['docker', 'inspect', '-f', '{{.State.Running}}', 'rk3588-meeting'], text=True).strip() == 'false'
    status['disk_free_after'] = shutil.disk_usage(ROOT).free
    (ROOT/('status-'+args.tag+'.json')).write_text(json.dumps(status, ensure_ascii=False, indent=2))
    print(json.dumps(status, ensure_ascii=False), flush=True)


if __name__ == '__main__':
    main()
