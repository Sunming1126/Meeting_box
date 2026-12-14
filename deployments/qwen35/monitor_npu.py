import json
from pathlib import Path
import re
import sys
import time

duration = float(sys.argv[1]) if len(sys.argv) > 1 else 45
samples = []
start = time.monotonic()
while time.monotonic() - start < duration:
    raw = Path('/sys/kernel/debug/rknpu/load').read_text()
    loads = [int(value) for value in re.findall(r'Core\d:\s*(\d+)%', raw)]
    if loads:
        samples.append({'t':round(time.monotonic()-start,2),'cores':loads})
    time.sleep(.2)
result = {'sample_count':len(samples),'duration_s':duration,'samples':samples}
if samples:
    result['peak_per_core_percent'] = [max(row['cores'][i] for row in samples) for i in range(3)]
    result['active_samples'] = sum(any(row['cores']) for row in samples)
out=Path('/home/sinz/rkllm-qwen35/state/npu-validation.json')
out.write_text(json.dumps(result,indent=2))
print(json.dumps({k:v for k,v in result.items() if k!='samples'}),flush=True)
