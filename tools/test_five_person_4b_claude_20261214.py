"""Same frozen sample/prompt as the five-model round, isolated Claude-distilled 4B only."""
from pathlib import Path
import sys

sys.path.insert(0, '/home/sinz/meeting-five-person-20261209')
import test_five_person_20261209 as suite

suite.ROOT = Path('/home/sinz/meeting-five-person-4b-claude-20261214')
suite.bench.ROOT = suite.ROOT
suite.bench.NAME = 'rk3588-fourb-claude-test'
suite.bench.MODELS = [dict(
    id='qwen4bclaude', name='qwen3.5-4b-claude-opus',
    path='/home/sinz/qwen35-4b-claude-20261214/models/qwen3.5-4b-claude-opus_w8a8_rk3588.rkllm',
    sha='PLACEHOLDER_SHA256',
    native=262144,
)]

if __name__ == '__main__':
    suite.ROOT.mkdir(exist_ok=True)
    assert __import__('shutil').disk_usage(suite.ROOT).free > 512*1024**2, 'Keep disk headroom'
    for name in ['input.txt','proposed-system-prompt.txt']:
        (suite.ROOT/name).write_bytes((Path('/home/sinz/meeting-five-person-20261209')/name).read_bytes())
    suite.main()