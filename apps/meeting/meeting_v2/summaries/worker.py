import json
import os
import threading
import time
from ..domain.contracts import canonical
from .llm_adapter import LocalModelAdapter,ModelBusy
from .fact_extractor import extract_snapshot

class SummaryWorker:
    def __init__(self,store,llm=None,*,start_thread=True):
        self.store=store;self.llm=llm or LocalModelAdapter();self.wake=threading.Event();self.stopped=threading.Event()
        self.pipeline=os.environ.get('MEETING_SUMMARY_PIPELINE','v1').strip().lower()
        self.thread=threading.Thread(target=self.run,name='meeting-v2-summary',daemon=True)
        if start_thread:self.thread.start()
    def run_once(self):
        with self.store.connection() as db:
            db.execute('BEGIN IMMEDIATE')
            job=db.execute("SELECT * FROM summaries WHERE state='queued' AND retry_after<=? ORDER BY created_ms,id LIMIT 1",(time.time(),)).fetchone()
            if job is None:return False
            db.execute("UPDATE summaries SET state='running' WHERE id=?",(job['id'],))
            source=db.execute('SELECT * FROM snapshots WHERE id=?',(job['snapshot_id'],)).fetchone()
            meeting=db.execute('SELECT * FROM meetings WHERE id=?',(job['meeting_id'],)).fetchone()
        try:
            if self.pipeline=='langgraph':
                from .multi_agent.langgraph_pipeline import run as run_pipeline
                result=run_pipeline(json.loads(source['body']),source['id'],meeting['created_ms'],
                                    meeting['timezone_minutes'],self.llm,run_id=job['id'],
                                    checkpoint=self.store.root/'summary-langgraph.sqlite3')
            elif self.pipeline=='v2':
                from .multi_agent.pipeline import run as run_pipeline
                result=run_pipeline(json.loads(source['body']),source['id'],meeting['created_ms'],meeting['timezone_minutes'],self.llm)
            else:
                result=extract_snapshot(json.loads(source['body']),meeting['created_ms'],meeting['timezone_minutes'],self.llm)
            for item in result['items']:
                for evidence in item['evidence']:evidence['sourceSnapshotId']=source['id']
            if self.pipeline=='langgraph':
                for action in result['conclusion']['actions']:
                    for evidence in action['evidence']:evidence['sourceSnapshotId']=source['id']
            with self.store.connection() as db:
                db.execute("UPDATE summaries SET state='done',body=?,error='' WHERE id=?",(canonical(result),job['id']))
        except ModelBusy:
            with self.store.connection() as db:db.execute("UPDATE summaries SET state='queued',retry_after=? WHERE id=?",(time.time()+3,job['id']))
        except Exception as error:
            # Never log transcript, model request headers, or credentials.
            with self.store.connection() as db:db.execute("UPDATE summaries SET state='error',error=? WHERE id=?",(str(error)[:500],job['id']))
        return True
    def run(self):
        while not self.stopped.is_set():
            if not self.run_once():self.wake.wait(.5);self.wake.clear()
    def close(self):
        self.stopped.set();self.wake.set()
        if self.thread.is_alive():self.thread.join(timeout=5)
