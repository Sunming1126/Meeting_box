"""Delete only the exact box-side 4B weight explicitly selected by the user."""
from pathlib import Path
import json
import os
import shutil
import subprocess

target = Path('/home/sinz/rkllm-qwen35/models/qwen3.5-4b_w8a8_rk3588.rkllm')
root = Path('/home/sinz/rkllm-qwen35/models').resolve()
assert target.is_file() and not target.is_symlink()
assert target.resolve().parent == root
assert target.stat().st_size == 5578247044
assert subprocess.check_output(['docker', 'inspect', '-f', '{{.State.Running}}', 'rk3588-meeting'], text=True).strip() == 'false'
assert not subprocess.check_output(['docker', 'ps', '-q'], text=True).strip(), 'Do not delete a model while a container may use it'
before = shutil.disk_usage('/').free
size = target.stat().st_size
target.unlink()
os.sync()
assert not target.exists()
print(json.dumps({'deleted': str(target), 'bytes': size, 'free_before': before,
                  'free_after': shutil.disk_usage('/').free, 'original_2b_kept': (root/'qwen3.5-2b_w8a8_rk3588.rkllm').is_file()}, indent=2))
