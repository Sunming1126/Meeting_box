"""A/B on the production 2B: 700-byte chunked extraction vs one whole-transcript call.

Runs inside the production container against its own LLM endpoint. Same SYSTEM prompt,
same temperature, same model, same window. No container restart, no meeting data written.
"""
import hashlib
import json
import time
import urllib.request
from pathlib import Path

from meeting_v2.summaries.fact_extractor import SYSTEM, extract_snapshot, resolve_date, deadline_supported
from meeting_v2.summaries.llm_adapter import LocalModelAdapter

OUT = Path('/tmp/single-pass-20261214')
OUT.mkdir(parents=True, exist_ok=True)
TRANSCRIPT = Path('/tmp/single-pass-input.txt')
MEETING_DATE = '2026-12-09'
CREATED_MS = 1796781600000  # 2026-12-09T10:00:00+08:00
TZ_MINUTES = 480
SINGLE_LIMIT = 4096


def save(name, value):
    (OUT / name).write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')


def health():
    with urllib.request.urlopen('http://127.0.0.1:8080/health', timeout=10) as response:
        return json.load(response)


def segments():
    rows = [line.strip() for line in TRANSCRIPT.read_text(encoding='utf-8').splitlines() if line.strip()]
    return [{'id': 'S%04d' % (i + 1), 'text': text} for i, text in enumerate(rows)]


def render(segs):
    return ''.join('[L%d] %s\n' % (i + 1, s['text']) for i, s in enumerate(segs))


def postprocess(result, mapping, available):
    """Mirrors fact_extractor.extract_snapshot lines 61-82 for the single-call arm."""
    items = []
    if not isinstance(result, dict) or not isinstance(result.get('items'), list):
        return items, 'items field missing'
    for row in result['items']:
        if not isinstance(row, dict) or row.get('kind') not in ('decision', 'proposal', 'task', 'open', 'info') \
                or not isinstance(row.get('text'), str):
            return items, 'invalid item shape'
        evidence = row.get('evidence')
        if isinstance(evidence, list):
            evidence = [e[1:-1] if isinstance(e, str) and e.startswith('[') and e.endswith(']') else e for e in evidence]
        if not isinstance(evidence, list) or not evidence or any(e not in available for e in evidence):
            return items, 'invalid evidence reference'
        supporting = '\n'.join(mapping[e]['text'] for e in evidence)
        owner = row.get('owner')
        due = row.get('dueRaw')
        review = False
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
                          evidence=[dict(segmentId=mapping[e]['id']) for e in dict.fromkeys(evidence)]))
    return items, None


def main():
    segs = segments()
    mapping = {'L%d' % (i + 1): s for i, s in enumerate(segs)}
    source = {'segments': segs}
    adapter = LocalModelAdapter()
    status = {
        'meetingDate': MEETING_DATE, 'createdMs': CREATED_MS, 'timezoneMinutes': TZ_MINUTES,
        'segmentCount': len(segs),
        'inputSha256': hashlib.sha256(TRANSCRIPT.read_bytes()).hexdigest(),
        'systemSha256': hashlib.sha256(SYSTEM.encode()).hexdigest(),
        'systemPrompt': SYSTEM,
        'initialHealth': health(), 'arms': {}, 'finished': False,
    }
    save('status.json', status)
    print('SEGMENTS %d SYSTEM_SHA %s' % (len(segs), status['systemSha256'][:16]), flush=True)

    # Arm A: the real production chunked path, traced call by call.
    calls = []

    def traced(system, user, limit=600):
        index = len(calls)
        started = time.monotonic()
        record = {'index': index, 'limit': limit, 'userSha256': hashlib.sha256(user.encode()).hexdigest(),
                  'labels': [t for t in mapping if '[' + t + ']' in user], 'user': user}
        try:
            result = adapter(system, user, limit)
            record['result'] = result
        except Exception as error:
            record['error'] = '%s: %s' % (type(error).__name__, error)
            record['wallSeconds'] = round(time.monotonic() - started, 2)
            record['healthAfter'] = health()
            calls.append(record)
            save('armA_calls.json', calls)
            raise
        record['wallSeconds'] = round(time.monotonic() - started, 2)
        record['healthAfter'] = health()
        calls.append(record)
        save('armA_calls.json', calls)
        print('A CALL %d labels=%d wall=%.1fs %s' % (
            index, len(record['labels']), record['wallSeconds'],
            json.dumps(record['healthAfter'].get('last_metrics', {}), ensure_ascii=False)), flush=True)
        return result

    started = time.monotonic()
    armA = {'mode': 'chunked700', 'perCallLimit': 600}
    try:
        armA['output'] = extract_snapshot(source, CREATED_MS, TZ_MINUTES, traced)
    except Exception as error:
        armA['error'] = '%s: %s' % (type(error).__name__, error)
    armA['wallSeconds'] = round(time.monotonic() - started, 2)
    armA['callCount'] = len(calls)
    armA['calls'] = calls
    status['arms']['A_chunked700'] = armA
    save('status.json', status)
    save('armA.json', armA)
    print('A DONE calls=%d wall=%.1fs items=%s error=%s' % (
        armA['callCount'], armA['wallSeconds'],
        len(armA.get('output', {}).get('items', [])), armA.get('error')), flush=True)

    # Arm B: one call, whole transcript, identical prompt; larger output budget.
    user = render(segs)
    started = time.monotonic()
    armB = {'mode': 'singleWholeTranscript', 'limit': SINGLE_LIMIT,
            'userSha256': hashlib.sha256(user.encode()).hexdigest(), 'user': user,
            'labels': list(mapping)}
    save('armB_request.json', {'system': SYSTEM, 'user': user, 'limit': SINGLE_LIMIT})
    try:
        result = adapter(SYSTEM, user, SINGLE_LIMIT)
        armB['rawResult'] = result
        items, problem = postprocess(result, mapping, set(mapping))
        armB['items'] = items
        armB['postprocessProblem'] = problem
        armB['summary'] = result.get('summary')
    except Exception as error:
        armB['error'] = '%s: %s' % (type(error).__name__, error)
    armB['wallSeconds'] = round(time.monotonic() - started, 2)
    armB['healthAfter'] = health()
    status['arms']['B_single'] = armB
    status['finished'] = True
    status['finalHealth'] = health()
    save('armB.json', armB)
    save('status.json', status)
    print('B DONE wall=%.1fs items=%s error=%s metrics=%s' % (
        armB['wallSeconds'], len(armB.get('items', [])), armB.get('error'),
        json.dumps(armB['healthAfter'].get('last_metrics', {}), ensure_ascii=False)), flush=True)
    print('FINAL HEALTH ' + json.dumps(status['finalHealth'], ensure_ascii=False), flush=True)


if __name__ == '__main__':
    main()