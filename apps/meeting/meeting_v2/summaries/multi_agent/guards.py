"""Deterministic evidence/reference gates. These do not prove semantic truth."""
import hashlib
import json
from copy import deepcopy


class ContractError(ValueError):
    pass


def content_hash(value):
    raw = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'))
    return hashlib.sha256(raw.encode()).hexdigest()


source_hash = content_hash


def require(condition, message):
    if not condition:
        raise ContractError(message)


def bind_evidence(segment, quote, evidence_id, *, char_start=None):
    """Offsets are Unicode code points, end-exclusive; never use fuzzy matching."""
    require(isinstance(quote, str) and bool(quote.strip()), 'Empty evidence')
    text = segment['text']
    if char_start is None:
        require(text.count(quote) == 1, 'Quote absent or ambiguous; supply exact offset')
        char_start = text.index(quote)
    require(type(char_start) is int and char_start >= 0, 'Invalid evidence offset')
    end = char_start + len(quote)
    require(text[char_start:end] == quote, 'Quote does not match original text')
    return dict(evidenceId=evidence_id, segmentId=segment['segmentId'], quote=quote,
                charStart=char_start, charEnd=end)


def validate_ledger(snapshot, ledger):
    require(snapshot['sourceHash'] == source_hash(snapshot['segments']), 'Snapshot hash mismatch')
    require(ledger['snapshotId'] == snapshot['snapshotId'] and ledger['sourceHash'] == snapshot['sourceHash'], 'Stale source')
    segments = {s['segmentId']: s for s in snapshot['segments']}
    require(len(segments) == len(snapshot['segments']), 'Duplicate segment IDs')
    evidence = {}
    for row in ledger['evidence']:
        require(row['evidenceId'] not in evidence, 'Duplicate evidence IDs')
        require(row['segmentId'] in segments, 'Unknown evidence segment')
        bound = bind_evidence(segments[row['segmentId']], row['quote'], row['evidenceId'], char_start=row['charStart'])
        require(bound == row, 'Invalid evidence range')
        evidence[row['evidenceId']] = row
    facts = {}
    for fact in ledger['facts']:
        require(fact['factId'] not in facts, 'Duplicate fact IDs')
        require(fact['kind'] in {'background','decision','action','proposal','open','constraint','risk'}, 'Invalid fact kind')
        require(fact['state'] in {'confirmed','proposed','conditional','undetermined','rejected','superseded'}, 'Invalid fact state')
        ids = fact['evidenceIds']
        require(bool(ids) and all(e in evidence for e in ids), 'Fact has missing evidence')
        support = '\n'.join(evidence[e]['quote'] for e in ids)
        speakers = {segments[evidence[e]['segmentId']].get('speaker') for e in ids}
        # Necessary lexical support only. Presence of a name does NOT prove ownership.
        for field in ('owner', 'proposedBy', 'dueRaw'):
            value = fact[field]
            supported = isinstance(value, str) and bool(value) and (value in support or field != 'dueRaw' and value in speakers)
            require(value is None or supported, 'Unsupported '+field)
        require(all(isinstance(q, str) and q.strip() for q in fact['qualifiers']), 'Invalid qualifier')
        facts[fact['factId']] = fact
    for relation in ledger['relations']:
        require(relation['type'] in {'supersedes','contradicts'}, 'Invalid relation')
        require(relation['fromFactId'] in facts and relation['toFactId'] in facts, 'Unknown related fact')
        require(relation['fromFactId'] != relation['toFactId'], 'Self relation')
        require(bool(relation['evidenceIds']) and all(e in evidence for e in relation['evidenceIds']), 'Relation has missing evidence')
        if relation['type'] == 'supersedes':
            require(facts[relation['toFactId']]['state'] == 'superseded', 'Old fact must be marked superseded')
    return facts


def all_claims(summary):
    yield 'title', summary['title']
    for section in ('background', 'decisions'):
        for claim in summary[section]:
            yield section, claim
    for section in ('overview', 'openIssues', 'constraints'):
        for claim in summary['conclusion'][section]:
            yield section, claim


def validate_summary(snapshot, ledger, summary):
    facts = validate_ledger(snapshot, ledger)
    require(summary['snapshotId'] == snapshot['snapshotId'] and summary['sourceHash'] == snapshot['sourceHash'], 'Stale summary')
    require(summary['ledgerHash'] == content_hash(ledger), 'Summary uses an old fact ledger')
    covered, claim_ids = set(), set()
    for section, claim in all_claims(summary):
        require(claim['claimId'] not in claim_ids, 'Duplicate claim IDs')
        claim_ids.add(claim['claimId'])
        ids = claim['factIds']
        require(bool(ids) and all(i in facts for i in ids), 'Claim references unknown facts')
        require(all(facts[i]['state'] != 'superseded' for i in ids), 'Claim cites superseded fact')
        if section == 'decisions':
            require(all(facts[i]['kind'] == 'decision' and facts[i]['state'] == 'confirmed' for i in ids), 'Proposal is not a decision')
        # A title alone is not coverage of the underlying decision/task.
        if section != 'title':
            covered.update(ids)
    for action in summary['conclusion']['actions']:
        ident = action['factId']
        require(ident in facts and facts[ident]['kind'] == 'action' and facts[ident]['state'] == 'confirmed', 'Unconfirmed action')
        covered.add(ident)
    required = {i for i,f in facts.items() if f['kind'] != 'background' and f['state'] != 'superseded'}
    return {'requiredFactIds': sorted(required), 'coveredFactIds': sorted(covered),
            'missingFactIds': sorted(required-covered)}


def canonical_actions(ledger, summary):
    """Owners/deadlines are copied from validated facts, never rewritten by summarizer."""
    facts = {f['factId']: f for f in ledger['facts']}
    return [dict(factId=a['factId'], task=facts[a['factId']]['text'],
                 owner=facts[a['factId']]['owner'], dueRaw=facts[a['factId']]['dueRaw'],
                 qualifiers=facts[a['factId']]['qualifiers'], evidenceIds=facts[a['factId']]['evidenceIds'])
            for a in summary['conclusion']['actions']]


def publication_gate(snapshot, ledger, summary, report):
    program_issues = []
    try:
        coverage = validate_summary(snapshot, ledger, summary)
    except ContractError as error:
        if str(error) not in ('Unconfirmed action','Proposal is not a decision'):
            raise
        # Keep the original candidate for semantic verification. Compute coverage
        # only from admissible entries; never silently rewrite the candidate.
        facts = {f['factId']:f for f in ledger['facts']}
        admissible = deepcopy(summary)
        admissible['decisions'] = [c for c in summary['decisions'] if all(facts[i]['kind']=='decision' and facts[i]['state']=='confirmed' for i in c['factIds'])]
        admissible['conclusion']['actions'] = [a for a in summary['conclusion']['actions'] if a['factId'] in facts and facts[a['factId']]['kind']=='action' and facts[a['factId']]['state']=='confirmed']
        coverage = validate_summary(snapshot,ledger,admissible)
        program_issues.append(dict(code='invalid_summary_classification',target='summarizer',explanation=str(error)))
    require(report['snapshotId'] == snapshot['snapshotId'] and report['sourceHash'] == snapshot['sourceHash'], 'Stale verification')
    require(report['ledgerHash'] == content_hash(ledger) and report['summaryHash'] == content_hash(summary), 'Verification belongs to an old ledger/draft')
    expected_segments = {s['segmentId'] for s in snapshot['segments']}
    claims = {c['claimId'] for _,c in all_claims(summary)}
    expected_facts = {f['factId'] for f in ledger['facts']}
    audits = report['audits']
    complete = (set(audits['sourceSegmentIds']) == expected_segments and
                set(audits['claimIds']) == claims and set(audits['factIds']) == expected_facts)
    issues = list(report['issues'])+program_issues
    passed = complete and not coverage['missingFactIds'] and not issues
    return dict(status='verified_draft' if passed else 'needs_review',
                auditComplete=complete, coverage=coverage, issues=issues,programIssues=program_issues)
