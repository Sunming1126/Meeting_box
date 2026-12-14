"""Run the frozen synthetic meeting using the box's active local model."""

import json
import os
from pathlib import Path
import sys

from meeting_v2.summaries.llm_adapter import LocalModelAdapter
from meeting_v2.summaries.multi_agent.langgraph_pipeline import run


class CallLog(list):
    def append(self, row):
        super().append(row)
        with (OUT / 'calls.jsonl').open('a', encoding='utf-8') as stream:
            stream.write(json.dumps(row, ensure_ascii=False) + '\n')
        print(json.dumps(row, ensure_ascii=False), flush=True)


def record_model(adapter):
    def call(system, user, limit):
        result = adapter(system, user, limit)
        with (OUT / 'responses.jsonl').open('a', encoding='utf-8') as stream:
            stream.write(json.dumps(dict(data=json.loads(user), response=result), ensure_ascii=False) + '\n')
        return result
    return call


ROOT = Path(__file__).resolve().parent
OUT = ROOT / 'evidence'
OUT.mkdir(exist_ok=True)


if __name__ == '__main__':
    lines = (ROOT / 'input.txt').read_text(encoding='utf-8').strip().split('\n\n')
    assert len(lines) == 26
    source = dict(segments=[dict(id=f'S{i:04d}', text=line) for i, line in enumerate(lines, 1)])
    adapter = LocalModelAdapter(os.environ.get('MEETING_TEST_LLM', 'http://127.0.0.1:8080'))
    print('MODEL', adapter.configuration(), flush=True)
    result = run(source, 'frozen-20261209', 1796781600000, 480, record_model(adapter), log=CallLog(),
                 checkpoint=OUT / 'checkpoints.sqlite3', run_id='frozen-20261209')
    (OUT / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    (OUT / 'answer.md').write_text(result['summary'], encoding='utf-8')
    print('DONE', result['status'], result['stats'], flush=True)
    sys.exit(0 if result['status'] == 'verified' else 2)
