"""Test the portable image with private temporary data, then restore original service."""
import json
import secrets
import subprocess
import time
from pathlib import Path

root = Path(__file__).resolve().parents[1]
adb = str(Path.home() / 'AppData/Local/Android/Sdk/platform-tools/adb.exe')
remote = '/home/sinz/meeting-docker/portable-check-20261127'
test_name = 'rk3588-portable-check'
output = root / 'tests/portable'
output.mkdir(exist_ok=True)


def call(*args, capture=False):
    return subprocess.run([adb, '-s', '1f25a7cf58fbe098', *args], check=True,
                          capture_output=capture, text=True, encoding='utf-8', errors='replace')


docs = json.loads(call('shell', 'curl -fsS http://127.0.0.1:8090/api/meetings', capture=True).stdout)
assert not any(d['state'] == 'recording' or d['summary_state'] == 'running' for d in docs), 'A real meeting is active; do not interrupt it'
call('shell', f'mkdir -p {remote}/data')
call('push', str(root / 'tests/meeting/verify_portable_image.py'), remote + '/verify.py')
call('push', str(root / 'tests/meeting/meeting-fixture.wav'), remote + '/fixture.wav')
call('shell', f"umask 077; head -c 32 /dev/urandom | od -An -tx1 | tr -d ' \\n' > {remote}/api_key")
was_running = call('shell', "docker inspect -f '{{.State.Running}}' rk3588-meeting", capture=True).stdout.strip() == 'true'
try:
    if was_running:
        call('shell', 'docker stop -t 25 rk3588-meeting')
    call('shell', f'docker run -d --name {test_name} --network none --device /dev/dri:/dev/dri '
         '--security-opt no-new-privileges:true '
         '-v /home/sinz/rkllm-qwen35/models:/app/llm/models:ro '
         '-v /home/sinz/meeting-app/models:/app/meeting/models:ro '
         f'-v {remote}/data:/app/meeting/data -v {remote}/api_key:/run/secrets/api_key:ro rk3588-meeting:1.1')
    call('shell', f'docker cp {remote}/verify.py {test_name}:/tmp/verify.py && docker cp {remote}/fixture.wav {test_name}:/tmp/fixture.wav')
    call('shell', f'docker exec {test_name} python -u /tmp/verify.py')
    call('shell', f'docker cp {test_name}:/tmp/portable-verification.json {remote}/verification.json')
    call('pull', remote + '/verification.json', str(output / 'image-verification.json'))
finally:
    # Remove only our temporary test container, never the user's deployment/data.
    state = subprocess.run([adb, '-s', '1f25a7cf58fbe098', 'shell', f'docker container inspect {test_name}'], capture_output=True)
    if state.returncode == 0:
        call('shell', f'docker stop -t 20 {test_name} && docker rm {test_name}')
    if was_running:
        call('shell', 'docker start rk3588-meeting')
        for attempt in range(90):
            try:
                r = call('shell', 'curl -fsS http://127.0.0.1:8080/health', capture=True)
                if json.loads(r.stdout).get('status') == 'ready':
                    break
            except (subprocess.CalledProcessError, ValueError):
                pass
            time.sleep(2)
        else:
            raise RuntimeError('Original model service did not recover')
        print('Original meeting/model container restored', flush=True)
