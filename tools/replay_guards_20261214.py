"""Replay the frozen chunked-extraction model output through old vs new guard logic.

Model output is fixed (tests/models/single-pass-20261214/out-v2/armA.json), so every
difference is attributable to the program-side guards alone -- no NPU time, no sampling variance.
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, str(ROOT / 'apps/meeting'))

from meeting_v2.summaries.fact_extractor import grounded_span, resolve_date
from meeting_v2.summaries import fact_extractor as new

EVIDENCE = ROOT / 'tests/models/single-pass-20261214/out-v2/armA.json'
INPUT = ROOT / 'tests/models/meeting-five-person-20261209/input.txt'
CREATED_MS = 1796781600000
TZ_MINUTES = 480

OLD_VERBS = r'完成|提交|交付|截止|截至|之前|前|到期'


def old_deadline_supported(raw, supporting):
    for clause in re.split(r'[，。；\n]', supporting):
        if raw not in clause:
            continue
        after = clause.split(raw, 1)[1]
        if re.match(r'\s*(?:不|未|尚未|没有|讨论|建议|提议)', after):
            continue
        if re.search(OLD_VERBS, after):
            return True
    return False


def old_guard(owner, due, supporting):
    review = False
    if owner is not None and (not isinstance(owner, str) or not owner or owner not in supporting):
        owner = None; review = True
    if due is not None and (not isinstance(due, str) or not due or due not in supporting):
        due = None; review = True
    if due is not None and not old_deadline_supported(due, supporting):
        due = None; review = True
    return owner, due, review


def new_guard(owner, due, supporting):
    review = False
    if owner is not None:
        span = grounded_span(owner, supporting)
        if span is None:
            owner = None; review = True
        else:
            owner = span
    if due is not None:
        span = grounded_span(due, supporting)
        if span is None or not new.deadline_supported(span, supporting):
            due = None; review = True
        else:
            due = span
    return owner, due, review


def load_segments():
    rows = [line.strip() for line in INPUT.read_text(encoding='utf-8').splitlines() if line.strip()]
    return {f'L{i+1}': text for i, text in enumerate(rows)}


def labels_of(evidence):
    return re.findall(r'L\d+', json.dumps(evidence, ensure_ascii=False))


def main():
    segments = load_segments()
    data = json.loads(EVIDENCE.read_text(encoding='utf-8'))
    changed = 0
    total = old_due = new_due = old_owner = new_owner = 0
    for call in data['calls']:
        for item in call['parsed'].get('items') or []:
            total += 1
            labels = labels_of(item.get('evidence'))
            supporting = '\n'.join(segments[label] for label in labels if label in segments)
            owner, due = item.get('owner'), item.get('dueRaw')
            o_owner, o_due, o_review = old_guard(owner, due, supporting)
            n_owner, n_due, n_review = new_guard(owner, due, supporting)
            old_due += o_due is not None; new_due += n_due is not None
            old_owner += o_owner is not None; new_owner += n_owner is not None
            if (o_owner, o_due) == (n_owner, n_due):
                continue
            changed += 1
            print(f"{','.join(labels)} kind={item['kind']}")
            print(f"  text     : {item['text']}")
            print(f"  OLD owner={o_owner!r} dueRaw={o_due!r} due={resolve_date(o_due, CREATED_MS, TZ_MINUTES)!r}")
            print(f"  NEW owner={n_owner!r} dueRaw={n_due!r} due={resolve_date(n_due, CREATED_MS, TZ_MINUTES)!r}")
            print()
    print(f'RAW ITEMS {total} CHANGED {changed}')
    print(f'owner kept: OLD {old_owner} -> NEW {new_owner}')
    print(f'dueRaw kept: OLD {old_due} -> NEW {new_due}')
    print(f'model supplied owner on {sum(1 for c in data["calls"] for i in c["parsed"]["items"] if i.get("owner") is not None)}/{total} items')


if __name__ == '__main__':
    main()