"""Independent text experiment runtime. Never registered with SummaryWorker."""
from copy import deepcopy
import json
from pathlib import Path
import time
import urllib.error
import urllib.request

from .evidence_store import assemble_ledger
from .guards import all_claims, content_hash, validate_ledger, validate_summary


def save(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')


class ExperimentClient:
    def __init__(self, base, output):
        self.base, self.output = base, Path(output)
        self.calls = []
        self.active = None
        self.health = self.get_health()
        if self.health['model'] != 'qwen3.5-2b' or self.health['context'] != 16384:
            raise RuntimeError('This experiment requires the existing 2B / 16K service')
        save(self.output/'initial-health.json', self.health)

    def get_health(self):
        with urllib.request.urlopen(self.base+'/health', timeout=5) as response:
            return json.load(response)

    def call(self, stage, system, value):
        payload = dict(model='qwen3.5-2b', temperature=.1, enable_thinking=False,
                       max_tokens=1024, stream=True,
                       messages=[dict(role='system', content=system),
                                 dict(role='user', content=json.dumps(value, ensure_ascii=False, separators=(',',':')))])
        key = content_hash(payload)
        folder = self.output/'calls'/key[:16]
        result_path = folder/'result.json'
        if result_path.exists():
            cached = json.loads(result_path.read_text(encoding='utf-8'))
            if not cached.get('error'):
                self.calls.append(dict(stage=stage, key=key[:16], cached=True, metrics=cached.get('metrics')))
                return cached['text']
        folder.mkdir(parents=True, exist_ok=True)
        save(folder/'request.json', payload)
        self.active = dict(stage=stage, key=key[:16], started=time.time())
        save(self.output/'progress.json', dict(active=self.active, completedCalls=len(self.calls), calls=self.calls))
        print('START '+stage+' '+key[:16], flush=True)
        # Do not interrupt a request already being served to another local client.
        for _ in range(180):
            if not self.get_health().get('busy'):
                break
            time.sleep(2)
        else:
            raise TimeoutError('2B remained busy; no production request was interrupted')
        raw, final, done = '', None, False
        started = time.monotonic()
        result = dict(stage=stage, key=key)
        try:
            request = urllib.request.Request(self.base+'/v1/chat/completions', json.dumps(payload).encode(), {'Content-Type':'application/json'})
            with (folder/'stream.txt').open('w', encoding='utf-8') as stream:
                with urllib.request.urlopen(request, timeout=900) as response:
                    for line in response:
                        if time.monotonic()-started > 900:
                            raise TimeoutError('Per-call 900s limit')
                        if not line.startswith(b'data: '):
                            continue
                        value = line[6:].decode().strip()
                        if value == '[DONE]':
                            done = True; break
                        event = json.loads(value)
                        if 'error' in event:
                            raise RuntimeError(str(event['error']))
                        choice = event['choices'][0]
                        piece = choice['delta'].get('content', '')
                        raw += piece; stream.write(piece); stream.flush()
                        if choice.get('finish_reason'):
                            final = event
            if not done or not final:
                raise RuntimeError('Incomplete model response')
            result.update(text=raw, usage=final.get('usage',{}), metrics=final.get('metrics',{}),
                          finishReason=final['choices'][0]['finish_reason'])
            if result['finishReason'] == 'length' or result['usage'].get('completion_tokens',0) >= 1023:
                raise RuntimeError('Output near 1024-token limit; must split or shorten, not silently truncate')
            if result['usage'].get('total_tokens',0) > self.health['context']:
                raise RuntimeError('Context exceeded')
        except Exception as error:
            result.update(error=str(error),text=raw)
            raise
        finally:
            result['wallSeconds'] = time.monotonic()-started
            save(result_path,result)
            self.calls.append(dict(stage=stage,key=key[:16],cached=False,wallSeconds=result['wallSeconds'],
                                   metrics=result.get('metrics'),error=result.get('error')))
            self.active = None
            save(self.output/'progress.json',dict(active=None,completedCalls=len(self.calls),calls=self.calls))
            print('END '+stage+' '+json.dumps(self.calls[-1],ensure_ascii=False),flush=True)
        return raw


class RoleAdapters:
    def __init__(self, client, validate_contract, prompt_dir):
        self.client, self.validate = client, validate_contract
        self.prompts = {name:(Path(prompt_dir)/(name+'.md')).read_text(encoding='utf-8') for name in ['extractor','summarizer','verifier']}
        self.failures = []
        self.round = -1

    def structured(self, role, stage, value, definition, validate_extra=None):
        errors = []
        for attempt in range(2):
            current = deepcopy(value)
            if errors:
                current['formatCorrection'] = dict(error=errors[-1], instruction='仅修正格式、引用或输出长度；不得补造事实。保持当前任务范围，简洁输出完整JSON。')
            try:
                raw = self.client.call(stage+f'/format-{attempt}',self.prompts[role],current).strip()
                if '</think>' in raw:
                    raw = raw.split('</think>',1)[1].strip()
                if raw.startswith('```') and raw.endswith('```'):
                    raw = raw.split('\n',1)[1].rsplit('```',1)[0].strip()
                def pairs(rows):
                    result = {}
                    for key,item in rows:
                        if key in result:raise ValueError('Duplicate JSON field '+key)
                        result[key] = item
                    return result
                parsed = json.loads(raw,object_pairs_hook=pairs)
                self.validate(definition,parsed)
                if validate_extra:
                    validate_extra(parsed)
                return parsed
            except Exception as error:
                errors.append(str(error)[:700])
        raise ValueError(stage+': '+' | '.join(errors))

    @staticmethod
    def fact_view(ledger, facts):
        evidence = {e['evidenceId']:e for e in ledger['evidence']}
        return [dict(**{k:f[k] for k in ['factId','kind','state','text','owner','proposedBy','dueRaw','qualifiers']},
                     sourceSegmentIds=list(dict.fromkeys(evidence[e]['segmentId'] for e in f['evidenceIds']))) for f in facts]

    def extractor(self, *, snapshot, previous, feedback):
        self.round += 1
        batches = [snapshot['segments'][i:i+4] for i in range(0,len(snapshot['segments']),4)]
        proposals = []
        self.failures = []
        def one(focus,label):
            value = dict(focusSegmentIds=[s['segmentId'] for s in focus],
                         task='提取当前给出的全部原文。逐段检查，不只提取第一件事；未知信息保持未知，跨段更正交后续核验。',
                         meetingDate=snapshot['meetingDate'],sourceSegments=focus)
            if feedback:
                relevant = [i for i in feedback['report']['issues'] if set(i['sourceSegmentIds']) & set(value['focusSegmentIds'])]
                if relevant:
                    value['verificationFeedback'] = [dict(code=i['code'],explanation=i['explanation'],evidence=i['evidence']) for i in relevant]
            def check(proposal):
                assemble_ledger(snapshot,proposal)
                focus_ids = {s['segmentId'] for s in focus}
                for row in proposal['facts']:
                    if not any(e['segmentId'] in focus_ids for e in row['evidence']):
                        raise ValueError('Fact outside requested focus; do not copy other sections')
            try:
                result = self.structured('extractor','extract/'+label,value,'ExtractionProposal',check)
                proposals.append((label,result))
            except ValueError as error:
                if len(focus)>1:
                    mid=len(focus)//2;one(focus[:mid],label+'a');one(focus[mid:],label+'b')
                else:
                    self.failures.append(dict(segmentIds=[s['segmentId'] for s in focus],error=str(error)))
        for i,focus in enumerate(batches):
            one(focus,f'{i+1:02d}')
        merged = dict(facts=[],relations=[])
        seen = set()
        for label,proposal in proposals:
            # Local IDs are namespaced before allocating IDs for the merged ledger.
            remap = {f['localId']:label+'-'+f['localId'] for f in proposal['facts']}
            for row in proposal['facts']:
                item=deepcopy(row);item['localId']=remap[row['localId']]
                signature=content_hash({k:v for k,v in item.items() if k!='localId'})
                if signature not in seen:
                    seen.add(signature);merged['facts'].append(item)
                else:
                    # Relations need a preserved target; do not dedup related records.
                    if proposal['relations']:merged['facts'].append(item)
            for row in proposal['relations']:
                item=deepcopy(row);item['fromLocalId']=remap[row['fromLocalId']];item['toLocalId']=remap[row['toLocalId']]
                merged['relations'].append(item)
        ledger=assemble_ledger(snapshot,merged)
        self.validate('FactLedger',ledger)
        save(self.client.output/f'round-{self.round}/extraction-proposals.json',proposals)
        save(self.client.output/f'round-{self.round}/facts.json',ledger)
        return ledger

    def summarizer(self, *, snapshot, ledger, previous, feedback):
        if not ledger['facts']:
            raise ValueError('No supported facts; cannot fabricate a meeting title')
        facts = [f for f in ledger['facts'] if f['state']!='superseded']
        buckets = [facts[i:i+8] for i in range(0,len(facts),8)]
        output = dict(schemaVersion='1.0',snapshotId=snapshot['snapshotId'],sourceHash=snapshot['sourceHash'],
                      ledgerHash=content_hash(ledger),title=None,background=[],decisions=[],
                      conclusion=dict(overview=[],actions=[],openIssues=[],constraints=[]))
        seen_actions=set();claim_number=0
        for index,focus in enumerate(buckets):
            ids={f['factId'] for f in focus}
            value=dict(focusFactIds=sorted(ids),requiredFactIds=[f['factId'] for f in focus if f['kind']!='background'],
                       allowedActionFactIds=[f['factId'] for f in focus if f['kind']=='action' and f['state']=='confirmed'],
                       allowedDecisionFactIds=[f['factId'] for f in focus if f['kind']=='decision' and f['state']=='confirmed'],
                       facts=self.fact_view(ledger,focus),globalTopics=[dict(kind=f['kind'],text=f['text']) for f in facts],
                       instruction='只对focus事实生成正文，全部字段都保留。actions只能列allowedActionFactIds，decisions只能引用allowedDecisionFactIds；允许列表为空时该字段必须为[]。其他无内容部分用[]。标题可以结合globalTopics。每段简洁，不重复长篇背景。')
            if feedback:
                value['verificationFeedback']=[dict(code=i['code'],explanation=i['explanation'],evidence=i['evidence']) for i in feedback['report']['issues']][:12]
                value['programFeedback']=feedback.get('programIssues',[])
            def check(proposal):
                candidate=dict(**{k:v for k,v in output.items() if k in ['schemaVersion','snapshotId','sourceHash','ledgerHash']},**proposal)
                try:
                    validate_summary(snapshot,ledger,candidate)
                except ValueError as error:
                    if str(error) not in ('Unconfirmed action','Proposal is not a decision'):
                        raise
                for section,claim in all_claims(candidate):
                    if any(i not in ids for i in claim['factIds']):raise ValueError('Only cite focus fact IDs')
            proposal=self.structured('summarizer',f'summarize/{index+1:02d}',value,'SummaryProposal',check)
            def unique(claim):
                nonlocal claim_number
                claim_number+=1
                return dict(claim,claimId=f'C{claim_number:04d}')
            if output['title'] is None:output['title']=unique(proposal['title'])
            for section in ('background','decisions'):
                output[section].extend(unique(c) for c in proposal[section])
            for section in ('overview','openIssues','constraints'):
                output['conclusion'][section].extend(unique(c) for c in proposal['conclusion'][section])
            for item in proposal['conclusion']['actions']:
                if item['factId'] not in seen_actions:
                    seen_actions.add(item['factId']);output['conclusion']['actions'].append(item)
        self.validate('SummaryDraft',output)
        save(self.client.output/f'round-{self.round}/summary.json',output)
        return output

    def verifier(self, *, snapshot, ledger, summary):
        report=dict(schemaVersion='1.0',snapshotId=snapshot['snapshotId'],sourceHash=snapshot['sourceHash'],
                    ledgerHash=content_hash(ledger),summaryHash=content_hash(summary),
                    audits=dict(sourceSegmentIds=[],factIds=[],claimIds=[]),issues=[])
        evidence={e['evidenceId']:e for e in ledger['evidence']}
        claims=[dict(claim,section=section) for section,claim in all_claims(summary)]
        tasks=[]
        for i in range(0,len(snapshot['segments']),6):
            focus=snapshot['segments'][i:i+6];ids={s['segmentId'] for s in focus}
            facts=[f for f in ledger['facts'] if any(evidence[e]['segmentId'] in ids for e in f['evidenceIds'])]
            fact_ids={f['factId'] for f in facts}
            tasks.append(('source_coverage',focus,facts,[c for c in claims if set(c['factIds']) & fact_ids]))
        for i in range(0,len(ledger['facts']),10):
            facts=ledger['facts'][i:i+10];fact_ids={f['factId'] for f in facts}
            selected=[c for c in claims if set(c['factIds']) & fact_ids]
            # Include all facts referenced by those claims, so no legitimate ID is hidden.
            linked=set().union(*(set(c['factIds']) for c in selected)) if selected else set()
            facts=[f for f in ledger['facts'] if f['factId'] in fact_ids|linked]
            source_ids={evidence[e]['segmentId'] for f in facts for e in f['evidenceIds']}
            focus=[s for s in snapshot['segments'] if s['segmentId'] in source_ids]
            tasks.append(('draft_fidelity',focus,facts,selected))
        failures=[]
        for index,(mode,focus,facts,selected) in enumerate(tasks):
            value=dict(auditMode=mode,focusSegmentIds=[s['segmentId'] for s in focus],
                       facts=self.fact_view(ledger,facts),claims=selected,
                       actionRows=[f for f in self.fact_view(ledger,facts) if f['factId'] in {a['factId'] for a in summary['conclusion']['actions']}],
                       sourceSegments=focus,
                       instruction='审计仅列出本次focusSegmentIds、facts和claims中实际检查的ID。源段中的姓名是发言者，不自动等于负责人。只比较原始期限，不换算日期。')
            def check(proposal):
                allowed=dict(sourceSegmentIds={s['segmentId'] for s in focus},factIds={f['factId'] for f in facts},claimIds={c['claimId'] for c in selected})
                for key,allowed_ids in allowed.items():
                    if not set(proposal['audits'][key]) <= allowed_ids:raise ValueError('Audit contains IDs outside supplied '+key)
                sources={s['segmentId']:s for s in snapshot['segments']}
                for issue in proposal['issues']:
                    for quote in issue['evidence']:
                        if quote['segmentId'] not in sources or quote['quote'] not in sources[quote['segmentId']]['text']:
                            raise ValueError('Verification evidence must be exact original quote')
            try:
                proposal=self.structured('verifier',f'verify/{index+1:02d}-{mode}',value,'VerificationProposal',check)
                for key in report['audits']:
                    report['audits'][key]=list(dict.fromkeys(report['audits'][key]+proposal['audits'][key]))
                for issue in proposal['issues']:
                    report['issues'].append(dict(issue,issueId=f'I{len(report["issues"])+1:04d}'))
            except ValueError as error:
                failures.append(dict(mode=mode,error=str(error)))
        # Incomplete technical stages must never be silently approved by an empty report.
        for failure in self.failures:
            segment=next(s for s in snapshot['segments'] if s['segmentId']==failure['segmentIds'][0])
            report['issues'].append(dict(issueId=f'I{len(report["issues"])+1:04d}',code='uncertain',target='extractor',severity='blocking',
                factIds=[],claimIds=[],sourceSegmentIds=failure['segmentIds'],explanation='该段提取未形成有效结果：'+failure['error'],
                evidence=[dict(segmentId=segment['segmentId'],quote=segment['text'])]))
        if failures:
            segment=snapshot['segments'][0]
            report['issues'].append(dict(issueId=f'I{len(report["issues"])+1:04d}',code='uncertain',target='both',severity='blocking',
                factIds=[],claimIds=[],sourceSegmentIds=[segment['segmentId']],explanation='核验批次存在技术失败，不能认定核验完成。',
                evidence=[dict(segmentId=segment['segmentId'],quote=segment['text'])]))
        self.validate('VerificationReport',report)
        save(self.client.output/f'round-{self.round}/verification.json',report)
        save(self.client.output/f'round-{self.round}/technical-failures.json',dict(extraction=self.failures,verification=failures))
        return report
