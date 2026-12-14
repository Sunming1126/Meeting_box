from pathlib import Path
import shutil
p=Path('/home/sinz/rkllm-qwen35/models/qwen3.5-4b_w8a8_rk3588.rkllm')
assert not p.exists()
assert shutil.disk_usage(p.parent).free > 5578247044+1024**3
with p.open('wb') as f:f.truncate(5578247044)
print('Target prepared')
