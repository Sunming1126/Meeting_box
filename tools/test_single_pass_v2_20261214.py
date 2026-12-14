"""A/B v2: chunked-700 vs whole-transcript single call, same production SYSTEM prompt.

Runs inside the production container against its own 2B endpoint (no restart, no data writes).
Output budget respects the deployed server cap of 1024 tokens. Evidence references are
normalized tolerantly so one format drift does not abort the arm; strict-mode acceptance is
recorded separately so the production failure rate is still measurable.
"""
import hashlib
import json
import re
import time
import urllib.error
import urllib.request
from pathlib import Path

from meeting_v2.summaries.fact_extractor import SYSTEM, resolve_date, deadline_supported

OUT = Path('/tmp/single-pass-v2-20261214')
OUT.mkdir(parents=True, exist_ok=True)
TRANSCRIPT = Path('/tmp/single-pass-input.txt')
CREATED_MS = 1796781600000  # 2026-12-09T10:00:00+08:00
TZ_MINUTES = 480
CHUNK_BYTES = 700
CHUNK_LIMIT = 600
SINGLE_LIMIT = 1024
KINDS = ('decision', 'proposal', 'task', 'open', 'info')


def save(name, value):
    (OUT / name).write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')


def health():
    with urllib.request.urlopen('http://127.0.0.1:8080/health', timeout=10) as response:
        return json.load(response)


def call(system, user, limit):
    payload = {'model': 'qwen3.5-2b',
               'messages': [{'role': 'system', 'content': system}, {'role': 'user', 'content': user}],
               'temperature': .1, 'max_tokens': limit, 'enable_thinking': False}
    request = urllib.request.Request('http://127.0.0.1:8080/v1/chat/completions',
                                     json.dumps(payload).encode(), {'Content-Type': 'application/json'})
    started = time.monotonic()
    record = {'limit': limit, 'requestBytes': len(json.dumps(payload).encode()),
              'userSha256': hashlib.sha256(user.encode()).hexdigest()}
    try:
        with urllib.request.urlopen(request, timeout=900) as response:
            body = json.load(response)
    except urllib.error.HTTPError as error:
        record.update(error='HTTP %s: %s' % (error.code, error.read().decode()[:500]),
                      wallSeconds=round(time.monotonic() - started, 2))
        return record
    choice = body['choices'][0]
    raw = choice['message'].get('content', '').strip()
    record.update(wallSeconds=round(time.monotonic() - started, 2), rawText=raw,
                  finishReason=choice.get('finish_reason'), usage=body.get('usage'),
                  truncated=choice.get('finish_reason') == 'length',
                  metrics=health().get('last_metrics'))
    start, end = raw.find('{'), raw.rfind('}')
    if start >= 0 and end > start:
        try:
            record['parsed'] = json.loads(raw[start:end + 1])
        except Exception as error:
            record['parseError'] = str(error)
    return record


def normalize_evidence(evidence, available):
    """Production accepts only a bare label; also recover labels embedded in longer strings."""
    if not isinstance(evidence, list):
        return [], False, 'evidence not a list'
    labels, strict = [], True
    for item in evidence:
        if not isinstance(item, str):
            strict = False
            continue
        if re.fullmatch(r'\[L\d+\]', item):
            labels.append(item[1:-1])
        elif re.fullmatch(r'L\d+', item):
            labels.append(item)
            strict = False
        else:
            found = re.findall(r'\[(L\d+)\]', item)
            if found:
                labels.extend(found)
                strict = False
            else:
                strict = False
    labels = [l for l in dict.fromkeys(labels) if l in available]
    return labels, strict and bool(labels), None


def postprocess(parsed, mapping, available):
    items, rejected = [], []
    if not isinstance(parsed, dict) or not isinstance(parsed.get('items'), list):
        return items, rejected, 'items field missing'
    for row in parsed['items']:
        if not isinstance(row, dict) or row.get('kind') not in KINDS or not isinstance(row.get('text'), str):
            rejected.append({'reason': 'invalid item shape', 'row': row})
            continue
        labels, strict, problem = normalize_evidence(row.get('evidence'), available)
        if not labels:
            rejected.append({'reason': problem or 'no valid evidence label', 'row': row})
            continue
        supporting = '\n'.join(mapping[e]['text'] for e in labels)
        owner, due, review = row.get('owner'), row.get('dueRaw'), False
        if owner is not None and (not isinstance(owner, str) or not owner or owner not in supporting):
            owner = None
            review = True
        if due is not None and (not isinstance(due, str) or not due or due not in supporting):
            due = None
            review = True
        if due is not None and not deadline_supported(due, supporting):
            due = None
            review = True
        if row['kind'] == 'decision' and ('建议' in supporting or '提议' in supporting) and '决定' not in supporting:
            review = True
        items.append(dict(kind=row['kind'], text=row['text'][:1000], owner=owner, dueRaw=due,
                          due=resolve_date(due, CREATED_MS, TZ_MINUTES), needsReview=review,
                          strictEvidenceAccepted=strict, rawEvidence=row.get('evidence'),
                          evidence=[dict(segmentId=mapping[e]['id']) for e in labels]))
    return items, rejected, None


def chunk(segs):
    parts, part = [], ''
    for i, seg in enumerate(segs):
        prefix = '[L%d] ' % (i + 1)
        line = ''
        for char in seg['text']:
            if len((prefix + line + char).encode()) > CHUNK_BYTES:
                if part:
                    parts.append(part)
                    part = ''
                parts.append(prefix + line)
                line = ''
            line += char
        line = prefix + line + '\n'
        if part and len((part + line).encode()) > CHUNK_BYTES:
            parts.append(part)
            part = ''
        part += line
    if part:
        parts.append(part)
    return parts


def main():
    rows = [l.strip() for l in TRANSCRIPT.read_text(encoding='utf-8').splitlines() if l.strip()]
    segs = [{'id': 'S%04d' % (i + 1), 'text': t} for i, t in enumerate(rows)]
    mapping = {'L%d' % (i + 1): s for i, s in enumerate(segs)}
    parts = chunk(segs)
    status = {'meetingDate': '2026-12-09', 'createdMs': CREATED_MS, 'segmentCount': len(segs),
              'inputSha256': hashlib.sha256(TRANSCRIPT.read_bytes()).hexdigest(),
              'systemSha256': hashlib.sha256(SYSTEM.encode()).hexdigest(),
              'serverOutputCap': SINGLE_LIMIT, 'chunkBytes': CHUNK_BYTES, 'chunkCount': len(parts),
              'initialHealth': health(), 'arms': {}, 'finished': False}
    save('status.json', status)
    print('SEGMENTS %d CHUNKS %d CAP %d' % (len(segs), len(parts), SINGLE_LIMIT), flush=True)

    armA = {'mode': 'chunked700', 'perCallLimit': CHUNK_LIMIT, 'calls': [], 'items': [], 'rejected': []}
    started = time.monotonic()
    for index, part in enumerate(parts):
        available = set(re.findall(r'\[(L\d+)\]', part))
        record = call(SYSTEM, part, CHUNK_LIMIT)
        record['index'] = index
        record['labels'] = sorted(available, key=lambda x: int(x[1:]))
        record['user'] = part
        parsed = record.get('parsed')
        if parsed is not None:
            items, rejected, problem = postprocess(parsed, mapping, available)
            record['summary'] = parsed.get('summary')
            armA['items'].extend(items)
            armA['rejected'].extend(rejected)
            record['itemCount'] = len(items)
            record['postprocessProblem'] = problem
        armA['calls'].append(record)
        save('armA.json', armA)
        print('A %d/%d labels=%s wall=%.1fs tokens=%s finish=%s items=%s' % (
            index + 1, len(parts), record['labels'], record['wallSeconds'],
            (record.get('usage') or {}).get('completion_tokens'), record.get('finishReason'),
            record.get('itemCount')), flush=True)
    armA['wallSeconds'] = round(time.monotonic() - started, 2)
    armA['promptTokensTotal'] = sum((c.get('usage') or {}).get('prompt_tokens', 0) for c in armA['calls'])
    armA['completionTokensTotal'] = sum((c.get('usage') or {}).get('completion_tokens', 0) for c in armA['calls'])
    armA['truncatedCalls'] = [c['index'] for c in armA['calls'] if c.get('truncated')]
    armA['strictRejectedItems'] = sum(1 for i in armA['items'] if not i['strictEvidenceAccepted'])
    status['arms']['A_chunked700'] = armA
    save('status.json', status)
    print('A DONE wall=%.1fs items=%d rejected=%d promptTokens=%d completionTokens=%d truncated=%s' % (
        armA['wallSeconds'], len(armA['items']), len(armA['rejected']),
        armA['promptTokensTotal'], armA['completionTokensTotal'], armA['truncatedCalls']), flush=True)

    user = ''.join('[L%d] %s\n' % (i + 1, s['text']) for i, s in enumerate(segs))
    armB = {'mode': 'singleWholeTranscript', 'limit': SINGLE_LIMIT, 'labels': list(mapping)}
    started = time.monotonic()
    record = call(SYSTEM, user, SINGLE_LIMIT)
    record['user'] = user
    armB['call'] = record
    parsed = record.get('parsed')
    if parsed is not None:
        items, rejected, problem = postprocess(parsed, mapping, set(mapping))
        armB['items'] = items
        armB['rejected'] = rejected
        armB['summary'] = parsed.get('summary')
        armB['postprocessProblem'] = problem
    else:
        armB['items'] = []
        armB['rejected'] = []
    armB['wallSeconds'] = round(time.monotonic() - started, 2)
    armB['strictRejectedItems'] = sum(1 for i in armB['items'] if not i['strictEvidenceAccepted'])
    status['arms']['B_single'] = armB
    status['finished'] = True
    status['finalHealth'] = health()
    save('armB.json', armB)
    save('status.json', status)
    print('B DONE wall=%.1fs items=%d rejected=%s finish=%s truncated=%s usage=%s' % (
        armB['wallSeconds'], len(armB['items']), len(armB['rejected']),
        record.get('finishReason'), record.get('truncated'),
        json.dumps(record.get('usage'), ensure_ascii=False)), flush=True)
    print('FINAL HEALTH ' + json.dumps(status['finalHealth'], ensure_ascii=False), flush=True)


if __name__ == '__main__':
    main()