import json
import sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'apps/meeting'))
from meeting_v2.summaries.fact_extractor import SYSTEM
from meeting_v2.summaries.llm_adapter import LocalModelAdapter
source=json.loads((ROOT/'tests/mobile_offline/20261206/box-v2-real-summary.json').read_text(encoding='utf-8'))['input']
prompt=''.join(f'[L{i+1}] {row["text"]}\n' for i,row in enumerate(source['segments']))
result=LocalModelAdapter('http://127.0.0.1:18180')(SYSTEM,prompt,600)
(ROOT/'tests/mobile_offline/20261206/v2-model-raw-json.json').write_text(json.dumps(dict(system=SYSTEM,user=prompt,result=result),ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(result,ensure_ascii=False))
