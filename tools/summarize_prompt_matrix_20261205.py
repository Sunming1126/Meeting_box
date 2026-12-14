"""Aggregate observed test counts; never equates JSON validity with factual accuracy."""
import json
import statistics
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]/'tests/models/prompt-matrix-20261205'
reviews=json.loads((ROOT/'reviews.json').read_text(encoding='utf-8')) if (ROOT/'reviews.json').exists() else {}
audit=json.loads((ROOT/'checks-audit.json').read_text(encoding='utf-8')) if (ROOT/'checks-audit.json').exists() else {}
groups={}
for file in sorted(ROOT.glob('*/matrix-*.json'))+sorted(ROOT.glob('*/validation-*.json')):
    r=json.loads(file.read_text(encoding='utf-8'));relative=file.relative_to(ROOT).as_posix()
    if relative in audit:r['automatic_checks']=audit[relative]
    key=(r['phase'],r['model'],r['variant'],r['temperature'])
    groups.setdefault(key,[]).append((r,reviews.get(relative),relative))
out=[]
for (phase,model,variant,temp),items in groups.items():
    speeds=[r.get('metrics',{}).get('tokens_per_second') for r,_,_ in items if r.get('metrics',{}).get('tokens_per_second') is not None]
    row=dict(phase=phase,model=model,variant=variant,temperature=temp,n=len(items),errors=sum(bool(r.get('error')) for r,_,_ in items),reviewed=sum(review is not None for _,review,_ in items),content_pass=sum(bool(review and review['content_pass']) for _,review,_ in items),json_valid=sum(r.get('automatic_checks',{}).get('json_valid',False) for r,_,_ in items),schema_valid=sum(r.get('automatic_checks',{}).get('schema_valid',False) for r,_,_ in items),exact_quotes=sum(bool(r.get('automatic_checks',{}).get('schema_valid') and not r.get('automatic_checks',{}).get('quote_errors')) for r,_,_ in items),strict_pass=sum(bool(review and review['content_pass'] and review.get('functional_pass',True) and r.get('automatic_checks',{}).get('schema_valid') and not r.get('automatic_checks',{}).get('quote_errors') and not r.get('near_limit') and not r.get('error')) for r,review,_ in items),near_limit=sum(bool(r.get('near_limit')) for r,_,_ in items),speed_range=[min(speeds),max(speeds)] if speeds else None,mean_wall_s=statistics.mean(r['wall_seconds'] for r,_,_ in items),peak_memory_mb=max(r.get('metrics',{}).get('memory_mb',0) for r,_,_ in items),max_prompt_tokens=max(r.get('usage',{}).get('prompt_tokens',0) for r,_,_ in items),all_within_context=all(r.get('within_context_budget',False) for r,_,_ in items),notes=[review['notes'] if review else '未人工复核' for _,review,_ in items],files=[f for _,_,f in items])
    out.append(row)
(ROOT/'aggregate.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
for r in out:
    print(json.dumps({k:v for k,v in r.items() if k not in ['notes','files']},ensure_ascii=False))
