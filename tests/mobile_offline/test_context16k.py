import importlib.util
import io
import json
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'apps/meeting'))
from meeting_v2.summaries.llm_adapter import LocalModelAdapter
from meeting_v2.summaries.fact_extractor import extract_snapshot

class ContextTests(unittest.TestCase):
    def test_native_http_formatter_accepts_previously_blocked_long_text(self):
        spec=importlib.util.spec_from_file_location('context16k_server',ROOT/'deployments/qwen35/server.py')
        server=importlib.util.module_from_spec(spec)
        with patch.dict(os.environ,{'RKLLM_CONTEXT':'16384'}):spec.loader.exec_module(server)
        text='记录核对：本段仅复核设备清单和已完成测试，不新增任务或日期。\n'*801
        self.assertGreater(len(text.encode()),65536)
        self.assertIn(text.strip(),server.format_messages([dict(role='user',content=text)]))
        with self.assertRaises(ValueError):server.format_messages([dict(role='user',content='a'*140000)])
    def test_adapter_uses_16k_health_and_timeout_sufficient_for_measured_prefill(self):
        health=io.BytesIO(json.dumps(dict(model='qwen3.5-2b',context=16384)).encode())
        response=io.BytesIO(json.dumps(dict(choices=[dict(finish_reason='stop',message=dict(content='{"summary":"测试","items":[]}'))],usage=dict(completion_tokens=10))).encode())
        with patch('urllib.request.urlopen',side_effect=[health,response]) as mocked:
            result=LocalModelAdapter()('只根据材料提取',' a'*3000)
            self.assertEqual(result['items'],[])
            self.assertEqual(mocked.call_args_list[1].kwargs['timeout'],900)
    def test_long_meeting_is_split_with_full_text_coverage_and_stable_line_ids(self):
        rows=[dict(id=str(i)*32,startSample=(i-1)*16000,endSample=i*16000,rawText=word*9000,text=word*9000) for i,word in [(1,' a'),(2,' b')]]
        recovered={'L1':'','L2':''};calls=[]
        def fake(system,part,limit):
            calls.append(part)
            label,text=part.split('] ',1)
            recovered[label[1:]]+=text.removesuffix('\n')
            self.assertLessEqual(len(part.encode()),701)
            return dict(summary='分块核对',items=[])
        extract_snapshot(dict(segments=rows),1796191200000,480,fake)
        self.assertGreater(len(calls),40)
        self.assertEqual(recovered['L1'],rows[0]['text'])
        self.assertEqual(recovered['L2'],rows[1]['text'])

if __name__=='__main__':unittest.main()
