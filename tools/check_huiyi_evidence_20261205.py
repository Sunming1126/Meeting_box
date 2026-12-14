"""Check recorded experiment invariants, not model factual correctness."""
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]/'tests/huiyi'
MODELS={'qwen08':'qwen3.5-0.8b','qwen2b':'qwen3.5-2b','qwen317b':'qwen3-1.7b','qwen253b':'qwen2.5-3b-instruct','deepseek15':'deepseek-r1-distill-qwen-1.5b'}
def main():
    rows=json.loads((ROOT/'comparison-data.json').read_text(encoding='utf-8'))
    hashes={};checks=[]
    for row in rows:
        raw=json.loads((ROOT/'requests'/row['request_file']).read_text(encoding='utf-8'))
        p=raw['request']
        assert p['model']==raw['response']['model']==MODELS[row['model']]
        loaded=json.loads((ROOT/(row['model']+'-load.json')).read_text(encoding='utf-8'))
        assert loaded['health']['model']==MODELS[row['model']]
        assert loaded['health']['context']==4096 and loaded['production_started'] is False
        assert 'max_tokens' not in p and 'max_completion_tokens' not in p
        assert p['temperature']==.2 and p['stream'] is False
        assert row['usage'].get('total_tokens',0)<=4096
        prompt=json.dumps(p['messages'],ensure_ascii=False,sort_keys=True).encode()
        digest=hashlib.sha256(prompt).hexdigest()
        hashes.setdefault(row['case'],set()).add(digest)
        checks.append({'model':row['model'],'case':row['case'],'prompt_sha256':digest,'client_status':row['client_status']})
    for case,hs in hashes.items():
        assert len(hs)==1,(case,'Prompts differed between models',hs)
    result={'runs':len(rows),'expected':15,'complete':len(rows)==15,'same_prompt_per_case':True,'temperature':.2,
            'client_max_tokens_absent':True,'recorded_total_tokens_max':max((r['usage'].get('total_tokens',0) for r in rows),default=0),
            'checks':checks}
    (ROOT/'evidence-checks.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in result.items() if k!='checks'},ensure_ascii=False))

if __name__=='__main__':main()
