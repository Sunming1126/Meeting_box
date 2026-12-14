import hashlib
import json
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
import uuid
from pathlib import Path
from unittest.mock import patch
from http.server import ThreadingHTTPServer
from contextlib import closing
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'apps/meeting'))
import mobile_gateway as gateway
from meeting_v2.services.meeting_service import MeetingService
from meeting_v2.domain.contracts import fingerprint,snapshot
from meeting_v2.models import distribution

class GatewayTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.original_data=gateway.DATA
        gateway.DATA=Path(self.temp.name);gateway.meeting_v2=None;gateway.initialize();gateway.meeting_v2.close()
        gateway.meeting_v2=MeetingService(gateway.DATA/'v2',model_root=gateway.DATA/'models',
            llm=lambda *args:dict(summary='先完成测试，上线日期未定',items=[dict(kind='decision',text='先完成测试',owner=None,dueRaw=None,evidence=['L1'])]))
        with closing(gateway.database()) as db, db:
            for name in ['alice','bob']:
                db.execute('INSERT INTO accounts VALUES(?,?,?)',(name,b'synthetic-salt',b'synthetic-hash'))
                db.execute('INSERT INTO sessions VALUES(?,?)',(gateway.digest('qa-token-'+name),name))
        self.server=ThreadingHTTPServer(('127.0.0.1',0),gateway.Handler)
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
        self.url=f'http://127.0.0.1:{self.server.server_port}'
    def tearDown(self):
        self.server.shutdown();self.server.server_close();gateway.meeting_v2.close()
        gateway.meeting_v2=None;gateway.DATA=self.original_data;self.temp.cleanup()
    def call(self,path,body=None,owner='alice',headers=None):
        h={'Content-Type':'application/json'}
        if owner:h['Authorization']='Bearer qa-token-'+owner
        if headers:h.update(headers)
        data=json.dumps(body).encode() if body is not None else None
        request=urllib.request.Request(self.url+path,data,h)
        try:
            with urllib.request.urlopen(request,timeout=5) as response:return response.status,response.read(),dict(response.headers)
        except urllib.error.HTTPError as error:return error.code,error.read(),dict(error.headers)
    def test_capabilities_models_and_old_route_are_independent_of_asr(self):
        status,body,_=self.call('/api/capabilities',owner=None)
        self.assertEqual(status,200);self.assertTrue(json.loads(body)['phone_transcript_v2'])
        with patch.object(gateway.Handler,'upstream',lambda *args:(200,[])):
            status,body,_=self.call('/api/meetings');self.assertEqual(status,200);self.assertEqual(json.loads(body),[])
        self.assertEqual(self.call('/api/v2/meetings/import',{},owner=None)[0],401)
        self.assertEqual(self.call('/api/capabilities',owner=None,headers={'Origin':'http://other'})[0],403)
    def test_authenticated_text_import_seal_summary_and_cross_account_denial(self):
        status,raw,_=self.call('/api/v2/meetings/import',dict(clientMeetingId=uuid.uuid4().hex,title='HTTP合成会议',createdMs=1796191200000))
        self.assertEqual(status,200);mid=json.loads(raw)['id']
        row=dict(id=uuid.uuid4().hex,startSample=0,endSample=16000,rawText='今天不决定上线日期，先完成测试。',text='今天不决定上线日期，先完成测试。')
        batch=dict(operationId=uuid.uuid4().hex,baseServerRevision=0,clientRevision=1,segments=[row])
        path=f'/api/v2/meetings/{mid}'
        self.assertEqual(self.call(path+'/transcript-batches',batch,owner='bob')[0],404)
        self.assertEqual(self.call(path+'/transcript-batches',batch)[0],200)
        self.assertEqual(self.call(path+'/transcript-batches',batch)[0],200)
        digest=fingerprint(snapshot([row]))
        _,raw,_=self.call(path+'/seal',dict(operationId=uuid.uuid4().hex,baseServerRevision=1,clientRevision=1,segmentCount=1,contentHash=digest))
        sealed=json.loads(raw)
        _,raw,_=self.call(path+'/summaries',dict(sourceSnapshotId=sealed['snapshotId'],contentHash=digest,requestId=uuid.uuid4().hex))
        job=json.loads(raw)
        gateway.meeting_v2.worker.wake.set()
        for _ in range(50):
            status,raw,_=self.call(path+'/summaries/'+job['id']);result=json.loads(raw)
            if result['state'] not in ('queued','running'):break
            threading.Event().wait(.02)
        self.assertEqual(result['state'],'done')
        self.assertEqual(self.call(path+'/summaries/'+job['id'],owner='bob')[0],404)
        self.assertEqual(self.call(path+'/snapshots/'+sealed['snapshotId'],owner='bob')[0],404)
    def test_model_range_download_has_fixed_whitelist_and_valid_headers(self):
        data=b'fixture-model';root=gateway.DATA/'models';root.mkdir()
        (root/'tokens.txt').write_bytes(data)
        with patch.dict(distribution.FILES,{'tokens':('tokens.txt',len(data),hashlib.sha256(data).hexdigest())}):
            status,body,headers=self.call('/api/models/mobile-asr/files/tokens',owner=None,headers={'Range':'bytes=4-'})
            self.assertEqual(status,206);self.assertEqual(body,data[4:])
            self.assertEqual(headers['Content-Range'],f'bytes 4-{len(data)-1}/{len(data)}')
            self.assertEqual(self.call('/api/models/mobile-asr/files/tokens',owner=None,headers={'Range':'bytes=999-'})[0],416)
        self.assertEqual(self.call('/api/models/mobile-asr/files/unknown',owner=None)[0],404)

if __name__=='__main__':unittest.main()
