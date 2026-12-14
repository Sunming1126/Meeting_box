import copy
import json
import sys
import tempfile
import unittest
import uuid
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'apps/meeting'))
from meeting_v2.domain.contracts import MeetingError,fingerprint,snapshot,strict_json
from meeting_v2.repositories.meeting_store import MeetingStore
from meeting_v2.summaries.fact_extractor import extract_snapshot,resolve_date
from meeting_v2.summaries.worker import SummaryWorker
from meeting_v2.summaries.llm_adapter import ModelBusy

def uid():return uuid.uuid4().hex
class MeetingTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.store=MeetingStore(self.temp.name)
        self.meta=dict(clientMeetingId=uid(),title='隔离合成稿',createdMs=1796191200000,timezoneMinutes=480)
        self.mid=self.store.create('alice',self.meta)['id']
        self.rows=[dict(id=uid(),startSample=0,endSample=16000,rawText='今天不决定上线日期，先完成测试。',text='今天不决定上线日期，先完成测试。')]
    def tearDown(self):self.temp.cleanup()
    def batch(self,rows=None,base=0,revision=1):
        return dict(operationId=uid(),baseServerRevision=base,clientRevision=revision,segments=rows or self.rows)
    def seal(self,rows=None,base=1,revision=1):
        return self.store.seal('alice',self.mid,dict(operationId=uid(),baseServerRevision=base,
            clientRevision=revision,segmentCount=len(rows or self.rows),contentHash=fingerprint(snapshot(rows or self.rows))))
    def test_idempotent_create_batch_and_account_isolation(self):
        self.assertEqual(self.store.create('alice',self.meta)['id'],self.mid)
        self.assertNotEqual(self.store.create('bob',self.meta)['id'],self.mid)
        payload=self.batch();first=self.store.batch('alice',self.mid,payload)
        self.assertEqual(self.store.batch('alice',self.mid,copy.deepcopy(payload)),first)
        seal=self.seal()
        with self.assertRaises(MeetingError) as error:self.store.get_snapshot('bob',self.mid,seal['snapshotId'])
        self.assertEqual(error.exception.status,404)
        changed=copy.deepcopy(payload);changed['segments'][0]['text']='不同内容'
        with self.assertRaises(MeetingError) as error:self.store.batch('alice',self.mid,changed)
        self.assertEqual(error.exception.status,409)
    def test_conflict_rolls_back_and_never_overwrites_raw_transcript(self):
        self.store.batch('alice',self.mid,self.batch())
        changed=copy.deepcopy(self.rows);changed[0]['rawText']='不可覆盖原文'
        with self.assertRaises(MeetingError):self.store.batch('alice',self.mid,self.batch(changed,1,2))
        # Reusing the unchanged base succeeds: the rejected write did not advance any version.
        changed=copy.deepcopy(self.rows);changed[0]['text']='人工修订'
        self.assertEqual(self.store.batch('alice',self.mid,self.batch(changed,1,2))['serverRevision'],2)
        with self.assertRaises(MeetingError):self.store.batch('alice',self.mid,self.batch(changed,1,3))
    def test_seal_requires_matching_count_hash_and_revision(self):
        self.store.batch('alice',self.mid,self.batch())
        for count,digest in [(2,fingerprint(snapshot(self.rows))),(1,'wrong')]:
            with self.assertRaises(MeetingError):self.store.seal('alice',self.mid,dict(operationId=uid(),baseServerRevision=1,clientRevision=1,segmentCount=count,contentHash=digest))
        self.assertEqual(self.seal()['contentHash'],fingerprint(snapshot(self.rows)))
    def test_old_summary_keeps_its_original_snapshot_after_edit(self):
        self.store.batch('alice',self.mid,self.batch());old=self.seal()
        request=dict(sourceSnapshotId=old['snapshotId'],contentHash=old['contentHash'],requestId=uid())
        job=self.store.enqueue_summary('alice',self.mid,request)
        self.assertEqual(self.store.enqueue_summary('alice',self.mid,request)['id'],job['id'])
        changed=copy.deepcopy(self.rows);changed[0]['text']='修订后仍先测试，日期未定。'
        self.store.batch('alice',self.mid,self.batch(changed,1,2));new=self.seal(changed,2,2)
        worker=SummaryWorker(self.store,lambda *args:dict(summary='先测试，上线日期未定',items=[dict(kind='decision',text='先完成测试',owner=None,dueRaw=None,evidence=['L1'])]),start_thread=False)
        worker.run_once()
        result=self.store.get_summary('alice',self.mid,job['id'])
        self.assertEqual(result['state'],'done');self.assertEqual(result['sourceSnapshotId'],old['snapshotId'])
        self.assertEqual(result['content']['items'][0]['evidence'][0]['sourceSnapshotId'],old['snapshotId'])
        self.assertEqual(self.store.get_snapshot('alice',self.mid,old['snapshotId'])['segments'][0]['text'],self.rows[0]['text'])
        self.assertEqual(self.store.get_snapshot('alice',self.mid,new['snapshotId'])['segments'][0]['text'],changed[0]['text'])
    def test_busy_model_requeues_the_same_persisted_job(self):
        self.store.batch('alice',self.mid,self.batch());sealed=self.seal()
        job=self.store.enqueue_summary('alice',self.mid,dict(sourceSnapshotId=sealed['snapshotId'],contentHash=sealed['contentHash'],requestId=uid()))
        def busy(*args):raise ModelBusy()
        worker=SummaryWorker(self.store,busy,start_thread=False);worker.run_once()
        self.assertEqual(self.store.get_summary('alice',self.mid,job['id'])['state'],'queued')
        with self.store.connection() as db:db.execute('UPDATE summaries SET retry_after=0')
        worker.llm=lambda *args:dict(summary='先测试',items=[]);worker.run_once()
        self.assertEqual(self.store.get_summary('alice',self.mid,job['id'])['state'],'done')
    def test_invalid_model_evidence_fails_without_deleting_transcript(self):
        self.store.batch('alice',self.mid,self.batch());sealed=self.seal()
        job=self.store.enqueue_summary('alice',self.mid,dict(sourceSnapshotId=sealed['snapshotId'],contentHash=sealed['contentHash'],requestId=uid()))
        worker=SummaryWorker(self.store,lambda *args:dict(summary='错误',items=[dict(kind='task',text='上线',evidence=['L999'])]),start_thread=False)
        worker.run_once()
        self.assertEqual(self.store.get_summary('alice',self.mid,job['id'])['state'],'error')
        self.assertEqual(len(self.store.get_snapshot('alice',self.mid,sealed['snapshotId'])['segments']),1)
    def test_annotations_are_private_idempotent_and_version_checked(self):
        self.store.batch('alice',self.mid,self.batch())
        payload=dict(operationId=uid(),baseAnnotationRevision=0,notes=[dict(id=uid(),text='私人提醒')],bookmarks=[self.rows[0]['id']])
        first=self.store.annotations('alice',self.mid,payload)
        self.assertEqual(first,self.store.annotations('alice',self.mid,payload))
        self.assertEqual(first['annotationRevision'],1)
        self.assertEqual(self.store.get_meeting('alice',self.mid)['annotations']['notes'][0]['text'],'私人提醒')
        with self.assertRaises(MeetingError):self.store.annotations('alice',self.mid,dict(payload,operationId=uid()))
        with self.assertRaises(MeetingError):self.store.get_meeting('bob',self.mid)
    def test_rejects_duplicate_json_keys_and_resolves_relative_dates_in_code(self):
        for raw in ['{"a":1,"a":2}','{"a":{"b":1,"b":2}}','{"a":NaN}']:
            with self.assertRaises(MeetingError):strict_json(raw)
        self.assertEqual(resolve_date('本周五',1796191200000,480),'2026-12-04')
        self.assertEqual(resolve_date('下周二',1796191200000,480),'2026-12-08')
    def test_unsubstantiated_owner_and_due_are_cleared_but_not_claimed_semantically_verified(self):
        result=extract_snapshot(snapshot(self.rows),1796191200000,480,
            lambda *args:dict(summary='先测试',items=[dict(kind='task',text='完成测试',owner='乙',dueRaw='今天',evidence=['L1'])]))
        row=result['items'][0];self.assertIsNone(row['owner']);self.assertIsNone(row['due']);self.assertTrue(row['needsReview'])
    def test_tokenizer_spacing_and_delivery_verbs_restore_verbatim_deadline_while_proposal_dates_stay_out(self):
        rows=[dict(id=uid(),startSample=0,endSample=16000,rawText='何静：试点说明由我来做，12月10日下班前交。',text='何静：试点说明由我来做，12月10日下班前交。'),
              dict(id=uid(),startSample=16000,endSample=32000,rawText='何静：我原本想提12月16日对外上线。',text='何静：我原本想提12月16日对外上线。')]
        result=extract_snapshot(snapshot(rows),1796781600000,480,
            lambda *args:dict(summary='测试',items=[
                dict(kind='task',text='试点说明交付',owner='何 静',dueRaw='１２ 月 １０ 日下班前',evidence=['L1']),
                dict(kind='proposal',text='对外上线',dueRaw='12月16日',evidence=['L2'])]))
        kept,proposal=result['items']
        self.assertEqual(kept['owner'],'何静')
        self.assertEqual(kept['dueRaw'],'12月10日下班前')
        self.assertIsNone(kept['due'])
        self.assertFalse(kept['needsReview'])
        self.assertIsNone(proposal['dueRaw']);self.assertTrue(proposal['needsReview'])
    def test_bracketed_source_label_normalizes_without_accepting_invented_evidence(self):
        result=extract_snapshot(snapshot(self.rows),1796191200000,480,
            lambda *args:dict(summary='测试',items=[dict(kind='info',text='测试',evidence=['[L1]'])]))
        self.assertEqual(result['items'][0]['evidence'][0]['segmentId'],self.rows[0]['id'])
        with self.assertRaises(MeetingError):
            extract_snapshot(snapshot(self.rows),1796191200000,480,
                lambda *args:dict(summary='测试',items=[dict(kind='info',text='测试',evidence=['[L999]'])]))

if __name__=='__main__':unittest.main()
