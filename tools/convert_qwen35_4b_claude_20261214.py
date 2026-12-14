"""Convert Jackrong Qwen3.5-4B Claude-Opus distilled HF weights to RKLLM W8A8.

Run inside WSL rkllm-env. The toolkit forces float32 on CPU (~18.6GB for 4B),
which exceeds this 16GB host. We intercept transformers from_pretrained to
instantiate the model in float16 (~9.3GB) and guard system memory so a failed
build aborts cleanly instead of OOM-killing the WSL VM.
"""
import os
import sys
import threading
import time

import torch
from transformers.modeling_utils import PreTrainedModel

_orig_from_pretrained = PreTrainedModel.from_pretrained.__func__


def _float16_from_pretrained(cls, *args, **kwargs):
    kwargs['dtype'] = torch.float16
    model = _orig_from_pretrained(cls, *args, **kwargs)
    try:
        p = next(model.parameters())
        print('PATCHED_FROM_PRETRAINED called; param_dtype=', p.dtype, flush=True)
    except Exception as e:
        print('PATCHED_FROM_PRETRAINED inspect_err', repr(e), flush=True)
    return model


PreTrainedModel.from_pretrained = classmethod(_float16_from_pretrained)


def _mem_available_kib():
    with open('/proc/meminfo') as f:
        for line in f:
            if line.startswith('MemAvailable:'):
                return int(line.split()[1])
    return 0


def _guard():
    while True:
        avail = _mem_available_kib()
        if avail < 700 * 1024:
            print(f'MEM_GUARD_ABORT MemAvailable={avail}kib', flush=True)
            os._exit(2)
        time.sleep(2)


threading.Thread(target=_guard, daemon=True).start()

from rkllm.api import RKLLM

MODEL = '/mnt/c/Users/sun/Desktop/myprojects/RK3588/downloads/qwen35-4b-claude-20261214'
OUT = '/mnt/c/Users/sun/Desktop/myprojects/RK3588/downloads/qwen35-4b-claude-20261214/qwen3.5-4b-claude-opus_w8a8_rk3588.rkllm'

print('LOAD_START float16-patched', flush=True)
llm = RKLLM()
ret = llm.load_huggingface(model=MODEL, device='cpu', dtype='float16')
print('LOAD_RET', ret, 'MemAvailable_kib', _mem_available_kib(), flush=True)
if ret != 0:
    print('load_huggingface failed', ret)
    sys.exit(1)
print('BUILD_START', flush=True)
ret = llm.build(
    do_quantization=True,
    quantized_dtype='w8a8',
    optimization_level=1,
    target_platform='rk3588',
    max_context=16384,
)
print('BUILD_RET', ret, 'MemAvailable_kib', _mem_available_kib(), flush=True)
if ret != 0:
    print('build failed', ret)
    sys.exit(1)
ret = llm.export_rkllm(OUT)
if ret != 0:
    print('export failed', ret)
    sys.exit(1)
print('EXPORT_OK', OUT)
llm.release()