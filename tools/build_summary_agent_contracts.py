"""Build the reviewable v1 handoff contract and synthetic examples, no LLM calls."""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'apps/meeting'))
from meeting_v2.summaries.multi_agent.guards import source_hash, bind_evidence, content_hash


def obj(properties, required=None):
    return dict(type='object', properties=properties, required=list(properties) if required is None else required, additionalProperties=False)


def array(items, minimum=0):
    return dict(type='array', items=items, minItems=minimum)


def ref(name):
    return {'$ref':'#/$defs/'+name}


STRING = dict(type='string', minLength=1)
NULLABLE = dict(type=['string','null'], minLength=1)
ID_LIST = dict(type='array', items=STRING, uniqueItems=True)
HASH = dict(type='string', pattern='^[0-9a-f]{64}$')
VERSION = dict(const='1.0')
HEADER = dict(schemaVersion=VERSION, snapshotId=STRING, sourceHash=HASH)


def build():
    definitions = {}
    definitions['Segment'] = obj(dict(segmentId=STRING, speaker=NULLABLE, text=STRING,
        startMs=dict(type=['integer','null'],minimum=0), endMs=dict(type=['integer','null'],minimum=0)))
    definitions['Snapshot'] = obj(dict(**HEADER, meetingId=STRING,
        meetingDate=dict(type=['string','null'],format='date'), timezone=STRING,
        segments=array(ref('Segment'),1)))
    definitions['Evidence'] = obj(dict(evidenceId=STRING, segmentId=STRING, quote=STRING,
        charStart=dict(type='integer',minimum=0),charEnd=dict(type='integer',minimum=1)))
    definitions['Fact'] = obj(dict(factId=STRING,
        kind=dict(enum=['background','decision','action','proposal','open','constraint','risk']),
        state=dict(enum=['confirmed','proposed','conditional','undetermined','rejected','superseded']),
        text=STRING, owner=NULLABLE, proposedBy=NULLABLE, dueRaw=NULLABLE,
        qualifiers=array(STRING), evidenceIds=dict(**ID_LIST,minItems=1)))
    definitions['Relation'] = obj(dict(type=dict(enum=['supersedes','contradicts']),
        fromFactId=STRING,toFactId=STRING,evidenceIds=dict(**ID_LIST,minItems=1)))
    definitions['FactLedger'] = obj(dict(**HEADER, facts=array(ref('Fact')),
        evidence=array(ref('Evidence')), relations=array(ref('Relation'))))
    definitions['Claim'] = obj(dict(claimId=STRING,text=STRING,factIds=dict(**ID_LIST,minItems=1)))
    definitions['SummaryDraft'] = obj(dict(**HEADER,ledgerHash=HASH,title=ref('Claim'),
        background=array(ref('Claim')),decisions=array(ref('Claim')),
        conclusion=obj(dict(overview=array(ref('Claim')),actions=array(obj(dict(factId=STRING))),
                            openIssues=array(ref('Claim')),constraints=array(ref('Claim'))))))
    definitions['SourceQuote'] = obj(dict(segmentId=STRING,quote=STRING,charStart=dict(type='integer',minimum=0)),required=['segmentId','quote'])
    definitions['Issue'] = obj(dict(issueId=STRING,
        code=dict(enum=['missing_fact','unsupported_claim','wrong_owner','wrong_deadline',
                        'proposal_as_decision','missing_qualifier','contradiction','invalid_evidence','uncertain']),
        target=dict(enum=['extractor','summarizer','both']),severity=dict(enum=['blocking','review']),
        factIds=ID_LIST,claimIds=ID_LIST,sourceSegmentIds=dict(**ID_LIST,minItems=1),
        explanation=STRING,evidence=array(ref('SourceQuote'),1)))
    definitions['VerificationReport'] = obj(dict(**HEADER,ledgerHash=HASH,summaryHash=HASH,
        audits=obj(dict(sourceSegmentIds=ID_LIST,factIds=ID_LIST,claimIds=ID_LIST)),
        issues=array(ref('Issue'))))
    # Model outputs stay small; server fills immutable hashes and global evidence IDs.
    raw_fact = dict(definitions['Fact']['properties'])
    raw_fact.pop('factId');raw_fact.pop('evidenceIds')
    raw_fact.update(localId=STRING,evidence=array(ref('SourceQuote'),1))
    definitions['ExtractionProposal'] = obj(dict(facts=array(obj(raw_fact)),
        relations=array(obj(dict(type=dict(enum=['supersedes','contradicts']),
            fromLocalId=STRING,toLocalId=STRING,evidence=array(ref('SourceQuote'),1))))))
    definitions['SummaryProposal'] = obj({k:v for k,v in definitions['SummaryDraft']['properties'].items() if k not in {*HEADER,'ledgerHash'}})
    definitions['VerificationProposal'] = obj({k:v for k,v in definitions['VerificationReport']['properties'].items() if k not in {*HEADER,'ledgerHash','summaryHash'}})
    definitions['Coverage'] = obj(dict(requiredFactIds=ID_LIST,coveredFactIds=ID_LIST,missingFactIds=ID_LIST))
    definitions['FinalResult'] = obj(dict(**HEADER,status=dict(enum=['verified_draft','needs_review','error']),
        ledger=dict(anyOf=[ref('FactLedger'),dict(type='null')]),
        summary=dict(anyOf=[ref('SummaryDraft'),dict(type='null')]),
        verification=dict(anyOf=[ref('VerificationReport'),dict(type='null')]),
        coverage=dict(anyOf=[ref('Coverage'),dict(type='null')]),
        error=dict(anyOf=[obj(dict(code=STRING,message=STRING)),dict(type='null')]),notice=STRING))
    definitions['FinalResult']['allOf'] = [{'if':{'properties':{'status':{'const':'verified_draft'}}},
        'then':{'properties':{'ledger':ref('FactLedger'),'summary':ref('SummaryDraft'),
                             'verification':ref('VerificationReport'),'coverage':ref('Coverage'),'error':{'type':'null'}}}}]
    definitions['Envelope'] = obj(dict(schemaVersion=VERSION,runId=STRING,
        stage=dict(enum=['source','facts','summary','verification','final']),attempt=dict(type='integer',minimum=0,maximum=2),
        snapshotId=STRING,sourceHash=HASH,
        model=obj(dict(name=STRING,contextWindow=dict(type='integer',minimum=1),promptVersion=STRING)),
        payload=dict(anyOf=[ref(n) for n in ['Snapshot','FactLedger','SummaryDraft','VerificationReport','FinalResult']])))
    definitions['Envelope']['allOf'] = [dict(
        **{'if':{'properties':{'stage':{'const':stage}}}},
        then={'properties':{'payload':ref(name)}})
        for stage,name in [('source','Snapshot'),('facts','FactLedger'),('summary','SummaryDraft'),('verification','VerificationReport'),('final','FinalResult')]]
    schema={'$schema':'https://json-schema.org/draft/2020-12/schema',
            '$id':'urn:boxmeeting:summary-agents:1.0',
            'title':'BoxMeeting three-agent summary handoff v1',
            '$ref':'#/$defs/Envelope','$defs':definitions}
    target=ROOT/'apps/meeting/meeting_v2/summaries/multi_agent/schemas/handoff.schema.json'
    target.write_text(json.dumps(schema,ensure_ascii=False,indent=2),encoding='utf-8')
    write_examples()
    print('Schema and synthetic contract examples generated; no inference performed.')


def write_examples():
    segments=[dict(segmentId='S0001',speaker='吴桐',text='下一阶段先做12人的内部试点，不对外发布。公开上线日期今天不定。',startMs=None,endMs=None),
              dict(segmentId='S0002',speaker='郑远',text='总结模型的优化我继续调查，但现在不能承诺完成时间。',startMs=None,endMs=None)]
    header=dict(schemaVersion='1.0',snapshotId='example-snapshot-1',sourceHash=source_hash(segments))
    snapshot=dict(**header,meetingId='example-meeting',meetingDate='2026-12-09',timezone='Asia/Shanghai',segments=segments)
    evidence=[bind_evidence(s,s['text'],f'E{i+1:04d}') for i,s in enumerate(segments)]
    def fact(ident,kind,text,owner,qualifiers,evidence_ids):
        return dict(factId=ident,kind=kind,state='confirmed',text=text,owner=owner,proposedBy=None,
                    dueRaw=None,qualifiers=qualifiers,evidenceIds=evidence_ids)
    ledger=dict(**header,evidence=evidence,relations=[],facts=[
        fact('F0001','decision','下一阶段开展12人内部试点',None,['不对外发布','公开上线日期未定'],['E0001']),
        fact('F0002','action','继续调查总结模型优化','郑远',['不能承诺完成时间'],['E0002'])])
    def claim(ident,text,ids):return dict(claimId=ident,text=text,factIds=ids)
    summary=dict(**header,ledgerHash=content_hash(ledger),title=claim('C0001','会议助手内部试点与模型调查',['F0001','F0002']),
        background=[],decisions=[claim('C0002','下一阶段开展12人内部试点，不对外发布，公开上线日期未定',['F0001'])],
        conclusion=dict(overview=[],actions=[dict(factId='F0002')],openIssues=[],constraints=[]))
    report=dict(**header,ledgerHash=content_hash(ledger),summaryHash=content_hash(summary),audits=dict(sourceSegmentIds=['S0001','S0002'],factIds=['F0001','F0002'],claimIds=['C0001','C0002']),issues=[])
    envelope=dict(schemaVersion='1.0',runId='example-run-1',stage='facts',attempt=0,
        snapshotId=header['snapshotId'],sourceHash=header['sourceHash'],
        model=dict(name='qwen3.5-2b',contextWindow=16384,promptVersion='extractor-v1'),payload=ledger)
    out=ROOT/'docs/summary-multi-agent/examples'
    out.mkdir(parents=True,exist_ok=True)
    for name,value in [('snapshot',snapshot),('facts',ledger),('summary',summary),('verification',report),('envelope',envelope)]:
        (out/(name+'.json')).write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf-8')


if __name__=='__main__':
    build()
