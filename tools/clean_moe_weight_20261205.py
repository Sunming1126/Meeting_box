from pathlib import Path
import shutil
p=Path('/home/sinz/qwen15-moe-test-20261204/models/Qwen1.5-MoE-A2.7B-Chat-IQ3_XXS.gguf')
assert str(p.resolve()) == str(p) and p.stat().st_size == 6345615328
p.unlink()
print('Removed exact MoE weight; free bytes:',shutil.disk_usage(p.parent).free)
