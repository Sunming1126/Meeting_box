"""Offline v2 pipeline tests: fixture model outputs only, no NPU requests."""
from copy import deepcopy
import json
import sys
import unittest
from pathlib import Path
import os
import tempfile
import threading
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'apps/meeting'))

from meeting_v2.domain.contracts import MeetingError
from meeting_v2.domain.contracts import fingerprint, snapshot
from meeting_v2.summaries.multi_agent import pipeline
from meeting_v2.summaries.multi_agent.pipeline import run
from meeting_v2.repositories.meeting_store import MeetingStore
from meeting_v2.summaries.worker import SummaryWorker


CREATED_MS = 1796781600000  # 2026-12-09T10:00+08
TZ = 480

SEGMENTS = [
    {'id': 'seg-1', 'text': '吴桐：会议确定下一阶段做12人内部试点，不对外发布。'},
    {'id': 'seg-2', 'text': '吴桐：孟然负责收集名单，明天下午五点前发给大家。'},
    {'id': 'seg-3', 'text': '郑远：我负责修复重连重复字幕问题，12月11日下班前提交修复包。'},
]


def source_body():
    return {'segments': deepcopy(SEGMENTS)}


class Fixture:
    """Queue-driven fake 2B. Dispatches by system prompt so stage order is free."""

    def __init__(self, queues):
        self.queues = queues
        self.calls = []

    def __call__(self, system, user, limit):
        stage = ('map' if system == pipeline.MAP_SYSTEM
                 else 'reduce' if system == pipeline.REDUCE_SYSTEM
                 else 'verify')
        queue = self.queues.get(stage, [])
        if not queue:
            raise AssertionError('unexpected %s call #%d' % (stage, len(self.calls) + 1))
        self.calls.append({'stage': stage, 'system': system, 'user': user, 'limit': limit})
        item = queue.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def map_reply(summary, items):
    return {'summary': summary, 'items': items}


def reduce_reply(title='内部试点推进会议'):
    return {'title': title, 'background': ['手机录音加本地转写，盒子生成总结'],
            'decisions': ['下一阶段做12人内部试点，不对外发布'],
            'conclusion': {'overview': ['明确了试点方向'],
                           'taskFactIds': [],
                           'openIssues': [], 'constraints': ['公开上线日期未定']}}


GOOD_MAP = map_reply('确定试点与分工', [
    {'kind': 'decision', 'text': '下一阶段做12人内部试点，不对外发布',
     'owner': None, 'proposedBy': None, 'dueRaw': None, 'evidence': ['L1']},
    {'kind': 'task', 'text': '孟然收集试点名单并发给大家',
     'owner': '孟然', 'proposedBy': None, 'dueRaw': '明天 下午 五点前', 'evidence': ['L2']},
    {'kind': 'task', 'text': '郑远提交重连重复字幕修复包',
     'owner': '郑远', 'proposedBy': None, 'dueRaw': '12 月 11 日下班前', 'evidence': ['L3']},
])


class PipelineV2Tests(unittest.TestCase):
    def test_worker_v2_flag_produces_format_version_2_body(self):
        previous = os.environ.get('MEETING_SUMMARY_PIPELINE')
        os.environ['MEETING_SUMMARY_PIPELINE'] = 'v2'
        try:
            temp = tempfile.TemporaryDirectory()
            store = MeetingStore(temp.name)
            mid = store.create('alice', dict(clientMeetingId=uuid.uuid4().hex, title='v2',
                                             createdMs=CREATED_MS, timezoneMinutes=TZ))['id']
            rows = [dict(id=uuid.uuid4().hex, startSample=0, endSample=16000,
                         rawText=segment['text'], text=segment['text']) for segment in SEGMENTS]
            store.batch('alice', mid, dict(operationId=uuid.uuid4().hex, baseServerRevision=0,
                                           clientRevision=1, segments=rows))
            sealed = store.seal('alice', mid, dict(operationId=uuid.uuid4().hex,
                                                   baseServerRevision=1, clientRevision=1,
                                                   segmentCount=len(rows),
                                                   contentHash=fingerprint(snapshot(rows))))
            store.enqueue_summary('alice', mid, dict(sourceSnapshotId=sealed['snapshotId'],
                                                     requestId=uuid.uuid4().hex,
                                                     contentHash=sealed['contentHash']))
            fixture = Fixture({'map': [deepcopy(GOOD_MAP)], 'reduce': [reduce_reply()],
                               'verify': [{'issues': []}, {'issues': []}]})
            worker = SummaryWorker(store, llm=fixture, start_thread=False)
            worker.run_once()
            with store.connection() as db:
                row = db.execute('SELECT state,body,error FROM summaries WHERE meeting_id=?', (mid,)).fetchone()
            self.assertEqual(row['state'], 'done', row['error'])
            body = json.loads(row['body'])
            self.assertEqual(body['formatVersion'], 2)
            for item in body['items']:
                for evidence in item['evidence']:
                    self.assertEqual(evidence['sourceSnapshotId'], sealed['snapshotId'])
            worker.close()
            temp.cleanup()
        finally:
            if previous is None:
                os.environ.pop('MEETING_SUMMARY_PIPELINE', None)
            else:
                os.environ['MEETING_SUMMARY_PIPELINE'] = previous

    def test_happy_path_verified_and_compatible_items(self):
        fixture = Fixture({'map': [deepcopy(GOOD_MAP)],
                           'reduce': [reduce_reply()],
                           'verify': [{'issues': []}, {'issues': []}]})
        body = run(source_body(), 'snap-1', CREATED_MS, TZ, fixture)
        self.assertEqual(body['status'], 'verified')
        self.assertEqual(body['formatVersion'], 2)
        self.assertEqual(body['pipeline'], 'multi-agent-v2')
        self.assertEqual(len(body['items']), 3)
        for item in body['items']:
            self.assertIn('segmentId', item['evidence'][0])
        tasks = body['conclusion']['actions']
        self.assertEqual([row['owner'] for row in tasks], ['孟然', '郑远'])
        self.assertEqual(tasks[0]['dueRaw'], '明天下午五点前')  # verbatim source wording
        self.assertEqual(tasks[1]['dueRaw'], '12月11日下班前')
        self.assertEqual(tasks[1]['due'], '2026-12-11')
        self.assertIn('### 行动项', body['summary'])
        self.assertIn('| 孟然 |', body['summary'])

    def test_unsupported_owner_and_deadline_cleared_with_review(self):
        bad = map_reply('x', [
            {'kind': 'task', 'text': '宋启完成测试方案', 'owner': '何静', 'proposedBy': None,
             'dueRaw': '12月11日', 'evidence': ['L2']},
            {'kind': 'task', 'text': '何静准备试点说明', 'owner': None, 'proposedBy': None,
             'dueRaw': '12月14日之前', 'evidence': ['L1']},
        ])
        fixture = Fixture({'map': [bad], 'reduce': [reduce_reply()], 'verify': [{'issues': []}, {'issues': []}]})
        body = run(source_body(), 's', CREATED_MS, TZ, fixture)
        self.assertTrue(body['items'][0]['needsReview'])
        self.assertIsNone(body['items'][0]['owner'])
        # 12月11日 appears in L3, not L2: whitespace-free but wrong segment, dropped.
        self.assertIsNone(body['items'][0]['dueRaw'])

    def test_merged_task_is_flagged_for_review(self):
        merged = map_reply('x', [
            {'kind': 'task', 'text': '孟然12月10日17:00前发名单；郑远12月11日下班前交修复包',
             'owner': '孟然', 'proposedBy': None, 'dueRaw': '12月10日17:00前', 'evidence': ['L2', 'L3']},
        ])
        fixture = Fixture({'map': [merged], 'reduce': [reduce_reply()], 'verify': [{'issues': []}, {'issues': []}]})
        body = run(source_body(), 's', CREATED_MS, TZ, fixture)
        self.assertTrue(body['items'][0]['needsReview'])

    def test_repair_round_remaps_affected_chunk_and_recovers(self):
        fixture = Fixture({'map': [deepcopy(GOOD_MAP), deepcopy(GOOD_MAP)],
                           'reduce': [reduce_reply(), reduce_reply()],
                           'verify': [
                               {'issues': [{'code': 'factMiss', 'text': '漏掉郑远修复期限', 'evidence': ['L3']}]},
                               {'issues': []},
                               {'issues': []}, {'issues': []}]})
        body = run(source_body(), 's', CREATED_MS, TZ, fixture)
        self.assertEqual(body['status'], 'verified')
        stages = [call['stage'] for call in fixture.calls]
        self.assertEqual(stages.count('map'), 2)
        second_map = [call for call in fixture.calls if call['stage'] == 'map'][1]
        self.assertIn('补齐', second_map['user'])
        reduce_calls = [call for call in fixture.calls if call['stage'] == 'reduce']
        self.assertNotIn('feedback', reduce_calls[0]['user'])
        self.assertIn('feedback', reduce_calls[1]['user'])

    def test_repair_still_failing_yields_needs_review(self):
        fixture = Fixture({'map': [deepcopy(GOOD_MAP), deepcopy(GOOD_MAP)],
                           'reduce': [reduce_reply(), reduce_reply()],
                           'verify': [{'issues': [{'code': 'factMiss', 'text': '缺', 'evidence': ['L2']}]},
                                      {'issues': []},
                                      {'issues': [{'code': 'factMiss', 'text': '仍缺', 'evidence': ['L1']}]},
                                      {'issues': []}]})
        body = run(source_body(), 's', CREATED_MS, TZ, fixture)
        self.assertEqual(body['status'], 'needs_review')
        self.assertTrue(body['issues'])

    def test_truncated_map_output_retries_then_fails(self):
        fixture = Fixture({'map': [MeetingError(422, '模型输出被截断'), MeetingError(422, '模型输出被截断')]})
        with self.assertRaises(MeetingError):
            run(source_body(), 's', CREATED_MS, TZ, fixture)

    def test_verify_issue_with_foreign_label_rejected(self):
        fixture = Fixture({'map': [deepcopy(GOOD_MAP)], 'reduce': [reduce_reply()],
                           'verify': [{'issues': [{'code': 'factMiss', 'text': 'x', 'evidence': ['L9']}]},
                                      {'issues': []}]})
        with self.assertRaises(MeetingError):
            run(source_body(), 's', CREATED_MS, TZ, fixture)

    def test_verify_invalid_code_rejected(self):
        fixture = Fixture({'map': [deepcopy(GOOD_MAP)], 'reduce': [reduce_reply()],
                           'verify': [{'issues': [{'code': 'maybe', 'text': 'x', 'evidence': ['L1']}]},
                                      {'issues': []}]})
        with self.assertRaises(MeetingError):
            run(source_body(), 's', CREATED_MS, TZ, fixture)

    def test_reduce_bad_task_reference_rejected(self):
        bad = reduce_reply()
        bad['conclusion']['taskFactIds'] = ['F9999']
        fixture = Fixture({'map': [deepcopy(GOOD_MAP)], 'reduce': [bad], 'verify': [{'issues': []}, {'issues': []}]})
        with self.assertRaises(MeetingError):
            run(source_body(), 's', CREATED_MS, TZ, fixture)

    def test_action_table_lists_all_tasks_even_when_reducer_forgets(self):
        lazy = reduce_reply()
        lazy['conclusion']['taskFactIds'] = ['F0002']
        fixture = Fixture({'map': [deepcopy(GOOD_MAP)], 'reduce': [lazy], 'verify': [{'issues': []}, {'issues': []}]})
        body = run(source_body(), 's', CREATED_MS, TZ, fixture)
        owners = {row['owner'] for row in body['conclusion']['actions']}
        self.assertEqual(owners, {'孟然', '郑远'})

    def test_empty_transcript_rejected(self):
        fixture = Fixture({})
        with self.assertRaises(MeetingError):
            run({'segments': []}, 's', CREATED_MS, TZ, fixture)

    def test_chunk_plan_matches_proven_700_byte_split(self):
        rows = [{'id': 'x', 'text': '字' * 500}, {'id': 'y', 'text': '字' * 500}]
        parts = pipeline.chunk_parts(rows)
        self.assertGreaterEqual(len(parts), 2)
        self.assertTrue(all(len(part.encode()) <= pipeline.CHUNK_BYTES + 32 for part in parts))


if __name__ == '__main__':
    unittest.main()
