"""Source ranges and proposal contracts for the on-device summary graph."""

import re
from datetime import date, datetime, timedelta
from functools import lru_cache
from pathlib import Path
import json

from jsonschema import Draft202012Validator

from ..fact_extractor import grounded_span
from .guards import ContractError, require

ROOT = Path(__file__).resolve().parent
CHUNK_BYTES = 700
SECTIONS = ('background', 'decisions', 'overview', 'openIssues', 'constraints')


@lru_cache
def validator(name):
    schema = json.loads((ROOT / 'schemas' / 'handoff.schema.json').read_text(encoding='utf-8'))
    return Draft202012Validator(dict(schema, **{'$ref': '#/$defs/' + name}))


def validate(name, value):
    error = next(validator(name).iter_errors(value), None)
    if error:
        path = '.'.join(map(str, error.absolute_path)) or name
        raise ContractError(f'{path} does not match {name} ({error.validator})')


def split_text(text, byte_budget):
    """Prefer full sentences; preserve every Unicode character and source offset."""
    start = 0
    while start < len(text):
        end = start
        size = 0
        boundary = start
        while end < len(text):
            char = text[end]
            size += len(char.encode())
            if size > byte_budget:
                break
            end += 1
            if char in '。！？；\n':
                boundary = end
        if end < len(text) and boundary > start:
            end = boundary
        yield start, end, text[start:end]
        start = end


def plan_chunks(segments):
    chunks = []
    core = []
    size = 0
    for index, segment in enumerate(segments, 1):
        for part, (start, end, text) in enumerate(split_text(segment['text'], CHUNK_BYTES - 24), 1):
            label = f'L{index}' + (f'.{part}' if start or end != len(segment['text']) else '')
            cost = len(text.encode()) + len(label) + 4
            if core and size + cost > CHUNK_BYTES:
                chunks.append(core)
                core, size = [], 0
            core.append(dict(segmentId=label, originalId=segment['id'], start=start, text=text,
                             speaker=segment.get('speaker')))
            size += cost
    if core:
        chunks.append(core)
    return [
        dict(id=f'B{i + 1}', core=core, depth=0,
             context=(chunks[i - 1][-1:] if i else []) + (chunks[i + 1][:1] if i + 1 < len(chunks) else []))
        for i, core in enumerate(chunks)
    ]


def split_chunk(chunk):
    core = chunk['core']
    if chunk['depth'] >= 4:
        return []
    if len(core) == 1:
        source = core[0]
        size = len(source['text'].encode())
        if size < 160:
            return []
        rows = [dict(source, segmentId=f"{source['segmentId']}.{index}", start=source['start'] + start, text=text)
                for index, (start, _, text) in enumerate(split_text(source['text'], size // 2), 1)]
        cores = [[row] for row in rows]
    else:
        mid = len(core) // 2
        cores = [core[:mid], core[mid:]]
    return [dict(chunk, id=f"{chunk['id']}.{index}", core=rows, depth=chunk['depth'] + 1)
            for index, rows in enumerate(cores, 1)]


def model_source(rows):
    return [dict(segmentId=row['segmentId'], speaker=row['speaker'], text=row['text']) for row in rows]


def bind_quotes(quotes, source):
    result = []
    for quote in quotes:
        row = source.get(quote['segmentId'])
        span = grounded_span(quote['quote'], row['text']) if row else None
        offset = quote.get('charStart')
        if offset is not None:
            require(span and row['text'][offset:offset + len(span)] == span, 'Invalid evidence offset')
        else:
            require(span and row['text'].count(span) == 1, 'Evidence missing, ambiguous or outside the supplied range')
            offset = row['text'].index(span)
        result.append(dict(quote, quote=span, originalId=row['originalId'], charStart=row['start'] + offset))
    return result


def candidates(proposal, chunk):
    validate('ExtractionProposal', proposal)
    core = {row['segmentId'] for row in chunk['core']}
    source = {row['segmentId']: row for row in chunk['context'] + chunk['core']}
    facts, local = [], {}
    for row in proposal['facts']:
        require(row['localId'] not in local, 'Duplicate local fact ID')
        evidence = bind_quotes(row['evidence'], source)
        require(any(e['segmentId'] in core for e in evidence), 'Fact needs core evidence')
        fact = dict(row, factId=f"{chunk['id']}F{len(facts) + 1}", evidence=evidence)
        local[row['localId']] = fact
        for field in ('owner', 'proposedBy', 'dueRaw'):
            value = row[field]
            if value is None:
                continue
            exact = next((span for e in evidence if (span := grounded_span(value, e['quote']))), None)
            if not exact and field != 'dueRaw' and any(value == source[e['segmentId']]['speaker'] for e in evidence):
                exact = value
            require(exact, f'{field} is missing from the cited source')
            fact[field] = exact
        facts.append(fact)
    for relation in proposal['relations']:
        new, old = local.get(relation['fromLocalId']), local.get(relation['toLocalId'])
        require(new and old and new is not old, 'Invalid related fact IDs')
        bind_quotes(relation['evidence'], source)
        if relation['type'] == 'supersedes':
            require(old['state'] == 'superseded', 'Superseded fact still marked active')
        else:
            # Preserve both versions while keeping contradictory actions out of the action table.
            new['state'] = old['state'] = 'undetermined'
    return facts


def audit_issues(report, core, source, facts, claims, *, target):
    if isinstance(report, dict) and isinstance(report.get('issues'), list):
        normalized = []
        for index, issue in enumerate(report['issues'], 1):
            if isinstance(issue, dict):
                issue = dict(issue, issueId=f'I{index}',
                             severity='review' if issue.get('severity') == 'review' else 'blocking')
                if target == 'extractor':
                    issue['target'] = target
            normalized.append(issue)
        report = dict(report, issues=normalized)
    validate('VerificationProposal', report)
    source_by_id = {row['segmentId']: row for row in source}
    expected = dict(sourceSegmentIds={row['segmentId'] for row in core},
                    factIds={row['factId'] for row in facts}, claimIds={row['claimId'] for row in claims})
    observed = set(report['audits']['sourceSegmentIds'])
    require(expected['sourceSegmentIds'] <= observed <= source_by_id.keys() and
            all(set(report['audits'][field]) == expected[field] for field in ('factIds', 'claimIds')),
            'Incomplete audit coverage or unknown IDs')
    for issue in report['issues']:
        require(set(issue['sourceSegmentIds']) <= source_by_id.keys(), 'Issue cites unknown source')
        require(set(issue['factIds']) <= expected['factIds'], 'Issue cites unknown fact')
        require(set(issue['claimIds']) <= expected['claimIds'], 'Issue cites unknown claim')
        if target:
            require(issue['target'] in (target, 'both'), 'Invalid issue target for this node')
        bind_quotes(issue['evidence'], source_by_id)
    return report['issues']


def due_date(raw, meeting_date):
    """Convert an unambiguous calendar date and retain any intraday wording in dueRaw."""
    if not raw or meeting_date is None:
        return None
    explicit = re.search(r'(?:(\d{4})年)?(\d{1,2})月(\d{1,2})日', raw)
    if explicit:
        try:
            return date(int(explicit[1] or meeting_date.year), int(explicit[2]), int(explicit[3])).isoformat()
        except ValueError:
            return None
    relative = re.search(r'今天|今日|明天|明日|后天|后日', raw)
    if relative:
        days = ('今天', '今日', '明天', '明日', '后天', '后日').index(relative[0]) // 2
        return (meeting_date + timedelta(days=days)).isoformat()
    week = re.search(r'(本周|这周|下周|下星期|星期|周)([一二三四五六日天])', raw)
    if week:
        weekday = '一二三四五六日'.index(week[2].replace('天', '日'))
        days = weekday - meeting_date.weekday() + (7 if week[1].startswith('下') else 0)
        if days < 0 and week[1] in ('周', '星期'):
            return None
        return (meeting_date + timedelta(days=days)).isoformat()
    return None


def due_at(raw, day, zone):
    """Resolve a single explicit clock time, leaving '下班前' and ambiguities verbatim."""
    if not raw or not day:
        return None
    digits = {'零': 0, '一': 1, '二': 2, '两': 2, '三': 3, '四': 4, '五': 5,
              '六': 6, '七': 7, '八': 8, '九': 9, '十': 10, '十一': 11, '十二': 12}
    pattern = (r'(上午|中午|下午|晚上|早上|凌晨)?\s*'
               r'(\d{1,2}[:：]\d{2}|[零一二两三四五六七八九十]{1,2}点|\d{1,2}点)'
               r'(半|\d{1,2}分)?(?![\d零一二两三四五六七八九十半点分:：])')
    matches = list(re.finditer(pattern, raw))
    if len(matches) != 1:
        return None
    period, clock, suffix = matches[0].groups()
    minute = 0
    if ':' in clock or '：' in clock:
        if suffix:
            return None
        hour, minute = map(int, re.split('[:：]', clock))
    else:
        number = clock[:-1]
        hour = int(number) if number.isascii() and number.isdigit() else digits.get(number)
        if hour is None:
            return None
        if suffix:
            minute = 30 if suffix == '半' else int(suffix[:-1])
    if period in ('下午', '晚上') and 1 <= hour < 12:
        hour += 12
    elif period == '中午' and hour in (1, 2):
        hour += 12
    elif period in ('凌晨', '早上', '上午') and hour == 12:
        return None
    elif period is None and 1 <= hour <= 12 and clock.endswith('点'):
        return None
    try:
        return datetime.fromisoformat(day).replace(hour=hour, minute=minute, tzinfo=zone).isoformat()
    except ValueError:
        return None
