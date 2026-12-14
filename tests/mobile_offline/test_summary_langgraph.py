import json
from importlib.util import find_spec
import sys
import tempfile
import unittest
import uuid
from datetime import date
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'apps' / 'meeting'))

if any(find_spec(package) is None for package in ('langgraph', 'jsonschema', 'sqlite_vec')):
    raise unittest.SkipTest('Optional backend dependencies: apps/meeting/requirements-langgraph.txt')

from meeting_v2.summaries.llm_adapter import ModelBusy, ModelOutputError
from meeting_v2.summaries.multi_agent.graph_contract import CHUNK_BYTES, due_date, plan_chunks
from meeting_v2.summaries.multi_agent.langgraph_pipeline import run
from meeting_v2.summaries.worker import SummaryWorker
from meeting_v2.domain.contracts import fingerprint, snapshot
from meeting_v2.repositories.meeting_store import MeetingStore


SOURCE = {'segments': [
    {'id': 'first', 'text': '宋启负责测试方案，本周五中午十二点前提交。'},
    {'id': 'second', 'text': '郑远负责修复重复字幕，12月11日下班前交修复包。'},
]}
REFERENCE = 1796781600000


class FakeModel:
    def __init__(self, *, missing_once=False, reject_always=False, busy_once=False):
        self.missing_once = missing_once
        self.reject_always = reject_always
        self.busy_once = busy_once
        self.events = []
        self.calls = 0

    def __call__(self, system, user, limit):
        assert limit == 1024
        data = json.loads(user)
        self.calls += 1
        if 'facts' not in data:
            self.events.append(('extract', [row['segmentId'] for row in data['core']]))
            rows = []
            for index, row in enumerate(data['core']):
                if self.missing_once and 'issues' not in data and index == 1:
                    continue
                owner = '宋启' if '宋启' in row['text'] else '郑远'
                raw = '本周五中午十二点前' if owner == '宋启' else '12月11日下班前'
                rows.append(dict(localId=f'f{index}', kind='action', state='confirmed',
                                 text='提交测试方案' if owner == '宋启' else '提交修复包',
                                 owner=owner, proposedBy=None, dueRaw=raw, qualifiers=[],
                                 evidence=[dict(segmentId=row['segmentId'], quote=row['text'])]))
            return dict(facts=rows, relations=[])
        if 'auditMode' in data:
            self.events.append(('verify', [row['segmentId'] for row in data['core']]))
            if self.busy_once:
                self.busy_once = False
                raise ModelBusy()
            issues = []
            if self.reject_always or len(data['facts']) < len(data['core']):
                row = data['core'][-1]
                issues.append(dict(issueId='i1', code='missing_fact', target='extractor', severity='blocking',
                                   factIds=[], claimIds=[], sourceSegmentIds=[row['segmentId']],
                                   explanation='缺少修复包任务', evidence=[dict(segmentId=row['segmentId'], quote=row['text'])]))
            return dict(audits=dict(sourceSegmentIds=[r['segmentId'] for r in data['core']],
                                    factIds=[r['factId'] for r in data['facts']], claimIds=[]), issues=issues)
        if 'claims' in data:
            self.events.append(('audit', []))
            return dict(audits=dict(sourceSegmentIds=[r['segmentId'] for r in data['core']],
                                    factIds=[r['factId'] for r in data['facts']],
                                    claimIds=[r['claimId'] for r in data['claims']]), issues=[])
        self.events.append(('draft', []))
        return dict(title=dict(claimId='c1', text='测试和字幕修复', factIds=[data['facts'][0]['factId']]),
                    background=[], decisions=[], conclusion=dict(overview=[], actions=[], openIssues=[], constraints=[]))


class LangGraphSummaries(unittest.TestCase):
    def test_feedback_reextracts_same_block_and_program_preserves_actions(self):
        model = FakeModel(missing_once=True)
        result = run(SOURCE, 'snap', REFERENCE, 480, model)
        self.assertEqual([name for name, _ in model.events], ['extract', 'verify', 'extract', 'verify', 'draft', 'audit'])
        self.assertEqual(model.events[0], model.events[2])
        self.assertEqual(result['status'], 'verified')
        self.assertEqual(result['formatVersion'], 2)
        actions = result['conclusion']['actions']
        self.assertEqual([(a['owner'], a['due']) for a in actions], [('宋启', '2026-12-11'), ('郑远', '2026-12-11')])
        self.assertEqual(actions[0]['dueRaw'], '本周五中午十二点前')
        self.assertEqual(actions[0]['dueAt'], '2026-12-11T12:00:00+08:00')
        self.assertIsNone(actions[1]['dueAt'])
        self.assertEqual(actions[1]['evidence'][0]['segmentId'], 'second')

    def test_failed_chunk_is_not_committed_after_one_retry(self):
        model = FakeModel(reject_always=True)
        result = run(SOURCE, 'snap', REFERENCE, 480, model)
        self.assertEqual(result['status'], 'needs_review')
        self.assertEqual(result['conclusion']['actions'], [])
        self.assertEqual(result['issues'][0]['segmentIds'], ['first', 'second'])
        self.assertEqual([name for name, _ in model.events], ['extract', 'verify', 'extract', 'verify'])

    def test_busy_resumes_at_checking_node(self):
        with tempfile.TemporaryDirectory() as directory:
            checkpoint = Path(directory) / 'checkpoints.sqlite'
            original = FakeModel(busy_once=True)
            with self.assertRaises(ModelBusy):
                run(SOURCE, 'snap', REFERENCE, 480, original, checkpoint=checkpoint, run_id='job')
            resumed = FakeModel()
            result = run(SOURCE, 'snap', REFERENCE, 480, resumed, checkpoint=checkpoint, run_id='job')
            self.assertEqual([name for name, _ in resumed.events], ['verify', 'draft', 'audit'])
            self.assertEqual(result['status'], 'verified')
            same = FakeModel()
            self.assertEqual(run(SOURCE, 'snap', REFERENCE, 480, same, checkpoint=checkpoint, run_id='job'), result)
            self.assertFalse(same.events)

    def test_truncated_output_splits_chunk_and_covers_both_halves(self):
        model = FakeModel()
        failed = False

        def truncate_first(system, user, limit):
            nonlocal failed
            data = json.loads(user)
            if not failed and 'facts' not in data and len(data['core']) > 1:
                failed = True
                raise ModelOutputError('truncated', 'test')
            return model(system, user, limit)

        result = run(SOURCE, 'snap', REFERENCE, 480, truncate_first)
        self.assertTrue(failed)
        self.assertEqual(result['status'], 'verified')
        self.assertEqual([action['owner'] for action in result['conclusion']['actions']], ['宋启', '郑远'])

    def test_long_ranges_preserve_every_character(self):
        text = '甲🙂和乙约定下一步。' * 250
        parts = plan_chunks([{'id': 'a', 'text': text}])
        rows = [row for part in parts for row in part['core']]
        self.assertGreater(len(parts), 1)
        self.assertEqual(''.join(row['text'] for row in rows), text)
        self.assertTrue(all(text[row['start']:].startswith(row['text']) for row in rows))
        self.assertTrue(all(len(row['text'].encode()) < CHUNK_BYTES for row in rows))
        self.assertIsNone(due_date('本周五中午十二点前', None))
        self.assertEqual(due_date('本周五中午十二点前', date(2026, 12, 9)), '2026-12-11')

    def test_long_ledger_is_summarized_in_batches_without_losing_actions(self):
        base = FakeModel()
        source = dict(segments=[dict(id=f'part-{i}', text=f'事项{i}，宋启负责测试方案，本周五中午十二点前提交。')
                                for i in range(23)])

        def distinct(system, user, limit):
            response = base(system, user, limit)
            if 'relations' in response:
                for fact in response['facts']:
                    fact['text'] = fact['evidence'][0]['quote'].split('，')[0]
            return response

        result = run(source, 'long-ledger', REFERENCE, 480, distinct)
        self.assertEqual(result['status'], 'verified')
        self.assertEqual([action['task'] for action in result['conclusion']['actions']],
                         [f'事项{i}' for i in range(23)])
        self.assertEqual(sum(name == 'draft' for name, _ in base.events), 3)

    def test_final_check_reopens_only_affected_source_block(self):
        model = FakeModel()
        source = dict(segments=[dict(row, text=f"{row['text']}{'记录详情。' * 24}") for row in SOURCE['segments']])
        repaired = False

        def flag_once(system, user, limit):
            nonlocal repaired
            data = json.loads(user)
            response = model(system, user, limit)
            if 'claims' in data and not repaired:
                repaired = True
                row = next(row for row in data['core'] if row['segmentId'] == 'L2')
                response['issues'] = [dict(issueId='i1', code='wrong_deadline', target='extractor', severity='blocking',
                                           factIds=[data['facts'][1]['factId']], claimIds=[],
                                           sourceSegmentIds=[row['segmentId']], explanation='重新核对修复包期限',
                                           evidence=[dict(segmentId=row['segmentId'], quote=SOURCE['segments'][1]['text'])])]
            return response

        result = run(source, 'reopen-one', REFERENCE, 480, flag_once)
        self.assertTrue(repaired)
        self.assertEqual(result['status'], 'verified')
        extracts = [parts for name, parts in model.events if name == 'extract']
        self.assertEqual(extracts, [['L1'], ['L2'], ['L2']])

    def test_program_owns_routing_metadata_and_draft_claim_ids(self):
        model = FakeModel(missing_once=True)
        claims = []

        def noisy_model(system, user, limit):
            data = json.loads(user)
            response = model(system, user, limit)
            if 'auditMode' in data:
                for issue in response['issues']:
                    issue.update(target='summarizer', severity='low')
            elif 'requiredFactIds' in data:
                response['conclusion']['overview'] = [
                    dict(claimId='c1', text='另有字幕修复任务', factIds=[data['facts'][1]['factId']])
                ]
            elif 'claims' in data:
                claims.extend(row['claimId'] for row in data['claims'])
            return response

        result = run(SOURCE, 'routing', REFERENCE, 480, noisy_model)
        self.assertEqual(result['status'], 'verified')
        self.assertEqual(claims, ['C1', 'C2'])

    def test_worker_routes_flagged_job_and_persists_snapshot_bound_evidence(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict('os.environ', {'MEETING_SUMMARY_PIPELINE': 'langgraph'}):
            store = MeetingStore(directory)
            meeting = store.create('alice', dict(clientMeetingId=uuid.uuid4().hex, title='同稿',
                                                 createdMs=REFERENCE, timezoneMinutes=480))['id']
            rows = [dict(id=uuid.uuid4().hex, startSample=i * 16000, endSample=(i + 1) * 16000,
                         rawText=segment['text'], text=segment['text']) for i, segment in enumerate(SOURCE['segments'])]
            store.batch('alice', meeting, dict(operationId=uuid.uuid4().hex, baseServerRevision=0,
                                              clientRevision=1, segments=rows))
            sealed = store.seal('alice', meeting, dict(operationId=uuid.uuid4().hex, baseServerRevision=1,
                                                      clientRevision=1, segmentCount=len(rows),
                                                      contentHash=fingerprint(snapshot(rows))))
            store.enqueue_summary('alice', meeting, dict(sourceSnapshotId=sealed['snapshotId'],
                                                        requestId=uuid.uuid4().hex, contentHash=sealed['contentHash']))
            worker = SummaryWorker(store, FakeModel(), start_thread=False)
            self.assertTrue(worker.run_once())
            self.assertFalse(worker.run_once())
            worker.close()
            with store.connection() as db:
                job = db.execute('SELECT state,body,error FROM summaries').fetchone()
            self.assertEqual(job['state'], 'done', job['error'])
            result = json.loads(job['body'])
            self.assertEqual(result['pipeline'], 'langgraph')
            self.assertEqual(len(result['conclusion']['actions']), 2)
            for row in result['items'] + result['conclusion']['actions']:
                anchor = row['evidence'][0]
                self.assertEqual(anchor['sourceSnapshotId'], sealed['snapshotId'])
                text = next(segment['text'] for segment in rows if segment['id'] == anchor['segmentId'])
                self.assertEqual(text[anchor['charStart']:anchor['charEnd']], anchor['quote'])


if __name__ == '__main__':
    unittest.main()
