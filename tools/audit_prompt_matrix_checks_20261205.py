"""Recheck raw outputs without overwriting original runtime evidence."""
import json
from pathlib import Path
from run_prompt_matrix_20261205 import check_json

root=Path(__file__).resolve().parents[1]/'tests/models/prompt-matrix-20261205'
out={}
for f in sorted(root.glob('*/matrix-*.json'))+sorted(root.glob('*/validation-*.json')):
    r=json.loads(f.read_text(encoding='utf-8'))
    if 'final_text' not in r:continue
    checks=check_json(r['final_text'],r['transcript'])
    out[f.relative_to(root).as_posix()]=checks
(root/'checks-audit.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
duplicates={k:v.get('parse_error') for k,v in out.items() if 'Duplicate JSON key' in v.get('parse_error','')}
print(json.dumps({'audited':len(out),'duplicates':duplicates},ensure_ascii=False))
