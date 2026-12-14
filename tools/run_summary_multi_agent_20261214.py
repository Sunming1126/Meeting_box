"""Standalone synthetic-text experiment; never writes the box or production meetings."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import time
import traceback

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools/multi-agent-deps'))
sys.path.insert(0,str(ROOT/'apps/meeting'))
from jsonschema import Draft202012Validator, FormatChecker
from meeting_v2.summaries.multi_agent.guards import source_hash, canonical_actions, publication_gate
from meeting_v2.summaries.multi_agent.orchestrator import MultiAgentPipeline
from meeting_v2.summaries.multi_agent.test_runtime import ExperimentClient, RoleAdapters, save


def validators():
    schema=json.loads((ROOT/'apps/meeting/meeting_v2/summaries/multi_agent/schemas/handoff.schema.json').read_text(encoding='utf-8'))
    Draft202012Validator.check_schema(schema)
    def validate(name,value):
        selected=dict(schema,**{'$ref':'#/$defs/'+name})
        errors=list(Draft202012Validator(selected,format_checker=FormatChecker()).iter_errors(value))
        if errors:
            error=errors[0]
            raise ValueError('Schema '+name+' at '+'.'.join(map(str,error.absolute_path))+': '+error.message[:500])
    return validate


def render(result):
    summary=result['summary'];ledger=result['ledger'];gate=result['gate']
    lines=['# '+summary['title']['text'],'','## 会议背景','']
    lines += ['- '+c['text'] for c in summary['background']] or ['暂无独立背景条目。']
    lines += ['','## 会议决策','']
    lines += ['- '+c['text'] for c in summary['decisions']] or ['暂无已确认决策条目。']
    lines += ['','## 会议结论','']
    lines += ['- '+c['text'] for c in summary['conclusion']['overview']]
    lines += ['','### 后续工作','','| 工作 | 负责人 | 原始期限 | 限制与条件 |','|---|---|---|---|']
    def cell(value):return (value or '未明确').replace('|','\\|').replace('\n',' ')
    facts={f['factId']:f for f in ledger['facts']}
    admissible_actions=[a for a in summary['conclusion']['actions'] if a['factId'] in facts and facts[a['factId']]['kind']=='action' and facts[a['factId']]['state']=='confirmed']
    safe_summary=dict(summary,conclusion=dict(summary['conclusion'],actions=admissible_actions))
    for row in canonical_actions(ledger,safe_summary):
        lines.append('| '+' | '.join([cell(row['task']),cell(row['owner']),cell(row['dueRaw']),cell('；'.join(row['qualifiers']))])+' |')
    blocked=len(summary['conclusion']['actions'])-len(admissible_actions)
    if blocked:lines+=['',f'另有{blocked}条模型生成的待办因事实类别或承诺状态不符被程序拦截，保留在原始结果供核对。']
    for title,field in [('提议与未决问题','openIssues'),('限制与风险','constraints')]:
        lines += ['',f'### {title}','']+['- '+c['text'] for c in summary['conclusion'][field]]
    lines += ['','---','流水线状态：'+gate['status']+'。这表示程序和本地模型的检查结果，不是人工确认的准确率。']
    return '\n'.join(lines)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--base',default='http://127.0.0.1:18080')
    parser.add_argument('--output',type=Path,default=ROOT/'tests/models/multi-agent-2b-20261214')
    parser.add_argument('--max-repairs',type=int,default=1,choices=[0,1,2])
    parser.add_argument('--validate-only',action='store_true')
    args=parser.parse_args();validate=validators()
    examples=ROOT/'docs/summary-multi-agent/examples'
    for name,definition in [('snapshot','Snapshot'),('facts','FactLedger'),('summary','SummaryDraft'),('verification','VerificationReport'),('envelope','Envelope')]:
        validate(definition,json.loads((examples/(name+'.json')).read_text(encoding='utf-8')))
    print('Schema and five examples valid',flush=True)
    if args.validate_only:return
    args.output.mkdir(parents=True,exist_ok=True)
    input_path=ROOT/'tests/models/meeting-five-person-20261209/input.txt'
    original=input_path.read_text(encoding='utf-8')
    segments=[]
    for block in original.strip().split('\n\n'):
        speaker=block.split('：',1)[0] if '：' in block else None
        segments.append(dict(segmentId=f'S{len(segments)+1:04d}',speaker=speaker,text=block,startMs=None,endMs=None))
    snapshot=dict(schemaVersion='1.0',snapshotId='five-person-20261209-v1',meetingId='synthetic-five-person',
                  sourceHash=source_hash(segments),meetingDate='2026-12-09',timezone='Asia/Shanghai',segments=segments)
    validate('Snapshot',snapshot);save(args.output/'snapshot.json',snapshot)
    (args.output/'input.txt').write_text(original,encoding='utf-8')
    prompt_dir=ROOT/'apps/meeting/meeting_v2/summaries/multi_agent/prompts'
    config=dict(synthetic=True,executionDate='2026-12-14',meetingDate='2026-12-09',
                inputSha256=hashlib.sha256(input_path.read_bytes()).hexdigest(),segments=len(segments),model='qwen3.5-2b',
                context=16384,temperature=.1,thinking=False,maxTokensPerCall=1024,maxSemanticRepairs=args.max_repairs,
                extractionFocusSegments=4,summaryFocusFacts=8,verificationSourceSegments=6,verificationFactBatch=10,
                extractionContext='current batch only; complete original is independently audited later',
                verificationContext='matching original/fact/draft windows; all original windows audited',
                productionFlowChanged=False,calendarConversion=False,
                prompts={n:hashlib.sha256((prompt_dir/(n+'.md')).read_bytes()).hexdigest() for n in ['extractor','summarizer','verifier']})
    save(args.output/'configuration.json',config)
    client=ExperimentClient(args.base,args.output);adapters=RoleAdapters(client,validate,prompt_dir)
    pipeline=MultiAgentPipeline(adapters.extractor,adapters.summarizer,adapters.verifier,validate,max_repairs=args.max_repairs)
    started=time.monotonic();status=dict(finished=False,status='running')
    save(args.output/'status.json',status)
    try:
        result=pipeline.run(snapshot)
        save(args.output/'result.json',result)
        (args.output/'summary.md').write_text(render(result),encoding='utf-8')
        status.update(status=result['gate']['status'],repairs=result['repairs'],factCount=len(result['ledger']['facts']),
                      issueCount=len(result['verification']['issues']),coverage=result['gate']['coverage'])
    except Exception as error:
        status.update(status='error',error=str(error))
        (args.output/'error.txt').write_text(traceback.format_exc(),encoding='utf-8')
        print('EXPERIMENT ERROR '+str(error),flush=True)
    finally:
        status.update(finished=True,wallSeconds=time.monotonic()-started,modelCalls=client.calls,
                      finalHealth=client.get_health())
        save(args.output/'status.json',status)
        print('FINISHED '+json.dumps({k:v for k,v in status.items() if k!='modelCalls'},ensure_ascii=False),flush=True)


if __name__=='__main__':main()
