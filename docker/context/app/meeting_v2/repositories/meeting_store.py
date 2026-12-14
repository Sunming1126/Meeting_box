import contextlib
import json
import secrets
import sqlite3
import threading
import time
import uuid
from pathlib import Path
from ..domain.contracts import MeetingError,canonical,fingerprint,identifier,integer,text,segment,snapshot

class MeetingStore:
    def __init__(self,root):
        self.root=Path(root);self.root.mkdir(parents=True,exist_ok=True)
        self.path=self.root/'meetings.sqlite3'
        with self.connection() as db:
            db.executescript('''
            PRAGMA journal_mode=WAL;
            CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS meetings(
              id TEXT PRIMARY KEY,owner TEXT NOT NULL,client_id TEXT NOT NULL,title TEXT NOT NULL,
              created_ms INTEGER NOT NULL,timezone_minutes INTEGER NOT NULL,server_revision INTEGER NOT NULL DEFAULT 0,
              client_revision INTEGER NOT NULL DEFAULT 0,sealed_snapshot TEXT,UNIQUE(owner,client_id));
            CREATE TABLE IF NOT EXISTS segments(
              meeting_id TEXT NOT NULL REFERENCES meetings(id),id TEXT NOT NULL,start_sample INTEGER NOT NULL,
              end_sample INTEGER NOT NULL,raw_text TEXT NOT NULL,text TEXT NOT NULL,PRIMARY KEY(meeting_id,id));
            CREATE TABLE IF NOT EXISTS operations(
              owner TEXT NOT NULL,id TEXT NOT NULL,hash TEXT NOT NULL,response TEXT NOT NULL,PRIMARY KEY(owner,id));
            CREATE TABLE IF NOT EXISTS snapshots(
              id TEXT PRIMARY KEY,meeting_id TEXT NOT NULL REFERENCES meetings(id),client_revision INTEGER NOT NULL,
              hash TEXT NOT NULL,body TEXT NOT NULL,UNIQUE(meeting_id,client_revision,hash));
            CREATE TABLE IF NOT EXISTS summaries(
              id TEXT PRIMARY KEY,meeting_id TEXT NOT NULL REFERENCES meetings(id),snapshot_id TEXT NOT NULL REFERENCES snapshots(id),
              request_id TEXT NOT NULL,config TEXT NOT NULL,state TEXT NOT NULL,body TEXT,error TEXT NOT NULL DEFAULT '',
              created_ms INTEGER NOT NULL,retry_after REAL NOT NULL DEFAULT 0,UNIQUE(meeting_id,request_id));
            CREATE TABLE IF NOT EXISTS annotations(
              meeting_id TEXT NOT NULL REFERENCES meetings(id),actor TEXT NOT NULL,body TEXT NOT NULL,PRIMARY KEY(meeting_id,actor));
            ''')
            db.execute('INSERT OR IGNORE INTO settings VALUES(?,?)',('box_id',uuid.uuid4().hex))
            # A previous process may have died during inference. Retry the same immutable job.
            db.execute("UPDATE summaries SET state='queued' WHERE state='running'")
    @contextlib.contextmanager
    def connection(self):
        db=sqlite3.connect(self.path,timeout=30);db.row_factory=sqlite3.Row
        db.execute('PRAGMA foreign_keys=ON')
        try:
            with db:yield db
        finally:db.close()
    @property
    def box_id(self):
        with self.connection() as db:return db.execute("SELECT value FROM settings WHERE key='box_id'").fetchone()[0]
    def owned(self,db,owner,mid):
        identifier(mid)
        row=db.execute('SELECT * FROM meetings WHERE id=? AND owner=?',(mid,owner)).fetchone()
        if row is None:raise MeetingError(404,'未找到会议')
        return row
    def transaction(self,owner,operation_id,payload,action):
        identifier(operation_id);digest=fingerprint(payload)
        with self.connection() as db:
            db.execute('BEGIN IMMEDIATE')
            old=db.execute('SELECT * FROM operations WHERE owner=? AND id=?',(owner,operation_id)).fetchone()
            if old:
                if old['hash']!=digest:raise MeetingError(409,'同一操作标识的内容冲突')
                return json.loads(old['response'])
            result=action(db)
            db.execute('INSERT INTO operations VALUES(?,?,?,?)',(owner,operation_id,digest,canonical(result)))
            return result
    def create(self,owner,payload):
        cid=identifier(payload.get('clientMeetingId'));title=text(payload.get('title','未命名会议'),100)
        created=integer(payload.get('createdMs'));zone=integer(payload.get('timezoneMinutes',480),-840,840)
        if payload.get('groupId') is not None:raise MeetingError(400,'本机离线会议暂为个人记录；群组会议请使用原群组入口')
        with self.connection() as db:
            db.execute('BEGIN IMMEDIATE')
            row=db.execute('SELECT * FROM meetings WHERE owner=? AND client_id=?',(owner,cid)).fetchone()
            if row is not None and (row['title']!=title or row['created_ms']!=created or row['timezone_minutes']!=zone):
                raise MeetingError(409,'相同本机会话标识对应不同元数据')
            if row is None:
                mid=uuid.uuid4().hex
                db.execute('INSERT INTO meetings(id,owner,client_id,title,created_ms,timezone_minutes) VALUES(?,?,?,?,?,?)',
                           (mid,owner,cid,title,created,zone))
                row=self.owned(db,owner,mid)
            return dict(id=row['id'],boxId=self.box_id,serverRevision=row['server_revision'],clientRevision=row['client_revision'])
    def list_meetings(self,owner):
        with self.connection() as db:
            return [self.meeting_metadata(row) for row in db.execute('SELECT * FROM meetings WHERE owner=? ORDER BY created_ms DESC,id',(owner,))]
    @staticmethod
    def meeting_metadata(row):
        return dict(id=row['id'],clientMeetingId=row['client_id'],title=row['title'],createdMs=row['created_ms'],
                    timezoneMinutes=row['timezone_minutes'],serverRevision=row['server_revision'],clientRevision=row['client_revision'],
                    sourceSnapshotId=row['sealed_snapshot'])
    def get_meeting(self,owner,mid):
        with self.connection() as db:
            row=self.owned(db,owner,mid)
            result=self.meeting_metadata(row);result['segments']=self.get_segments(db,mid)
            result['summaries']=[self.summary_row(s) for s in db.execute('SELECT * FROM summaries WHERE meeting_id=? ORDER BY created_ms DESC,id',(mid,))]
            annotations=db.execute('SELECT body FROM annotations WHERE meeting_id=? AND actor=?',(mid,owner)).fetchone()
            result['annotations']=json.loads(annotations[0]) if annotations else dict(notes=[],bookmarks=[])
            return result
    def get_segments(self,db,mid):
        return [dict(id=r['id'],startSample=r['start_sample'],endSample=r['end_sample'],rawText=r['raw_text'],text=r['text'])
                for r in db.execute('SELECT * FROM segments WHERE meeting_id=? ORDER BY start_sample,id',(mid,))]
    def batch(self,owner,mid,payload):
        identifier(mid);base=integer(payload.get('baseServerRevision'));revision=integer(payload.get('clientRevision'))
        rows=payload.get('segments')
        if not isinstance(rows,list) or not 1<=len(rows)<=100:raise MeetingError(400,'转写批次数量有误')
        rows=[segment(r) for r in rows]
        if len({r['id'] for r in rows})!=len(rows):raise MeetingError(400,'转写段重复')
        def apply(db):
            meeting=self.owned(db,owner,mid)
            if meeting['server_revision']!=base or revision<meeting['client_revision']:raise MeetingError(409,'会议版本冲突，请保留本地修改并刷新')
            for row in rows:
                old=db.execute('SELECT * FROM segments WHERE meeting_id=? AND id=?',(mid,row['id'])).fetchone()
                if old and (old['raw_text']!=row['rawText'] or old['start_sample']!=row['startSample'] or old['end_sample']!=row['endSample']):
                    raise MeetingError(409,'不能覆盖原始识别结果或音频区间')
                db.execute('INSERT INTO segments VALUES(?,?,?,?,?,?) ON CONFLICT(meeting_id,id) DO UPDATE SET text=excluded.text',
                           (mid,row['id'],row['startSample'],row['endSample'],row['rawText'],row['text']))
            db.execute('UPDATE meetings SET server_revision=server_revision+1,client_revision=?,sealed_snapshot=NULL WHERE id=?',(revision,mid))
            return dict(serverRevision=base+1,clientRevision=revision)
        return self.transaction(owner,payload.get('operationId'),dict(meetingId=mid,action='batch',payload=payload),apply)
    def seal(self,owner,mid,payload):
        def apply(db):
            meeting=self.owned(db,owner,mid)
            if integer(payload.get('baseServerRevision'))!=meeting['server_revision'] or integer(payload.get('clientRevision'))!=meeting['client_revision']:
                raise MeetingError(409,'会议版本尚未同步完整')
            body=snapshot(self.get_segments(db,mid));digest=fingerprint(body)
            if integer(payload.get('segmentCount'))!=len(body['segments']) or payload.get('contentHash')!=digest:
                raise MeetingError(409,'转写段数或内容校验不一致，暂不总结')
            if not body['segments']:raise MeetingError(400,'没有可总结的文字')
            sid=uuid.uuid4().hex
            db.execute('INSERT OR IGNORE INTO snapshots VALUES(?,?,?,?,?)',(sid,mid,meeting['client_revision'],digest,canonical(body)))
            sid=db.execute('SELECT id FROM snapshots WHERE meeting_id=? AND client_revision=? AND hash=?',(mid,meeting['client_revision'],digest)).fetchone()[0]
            db.execute('UPDATE meetings SET sealed_snapshot=? WHERE id=?',(sid,mid))
            return dict(snapshotId=sid,contentHash=digest,clientRevision=meeting['client_revision'],serverRevision=meeting['server_revision'])
        return self.transaction(owner,payload.get('operationId'),dict(meetingId=mid,action='seal',payload=payload),apply)
    def get_snapshot(self,owner,mid,sid):
        with self.connection() as db:
            self.owned(db,owner,mid)
            row=db.execute('SELECT * FROM snapshots WHERE id=? AND meeting_id=?',(identifier(sid),mid)).fetchone()
            if row is None:raise MeetingError(404,'未找到原文版本')
            return dict(id=sid,sourceRevision=row['client_revision'],contentHash=row['hash'],**json.loads(row['body']))
    def enqueue_summary(self,owner,mid,payload):
        sid=identifier(payload.get('sourceSnapshotId'));request_id=identifier(payload.get('requestId'))
        config=canonical({'template':'meeting-facts-v1'})
        with self.connection() as db:
            db.execute('BEGIN IMMEDIATE');meeting=self.owned(db,owner,mid)
            old=db.execute('SELECT * FROM summaries WHERE meeting_id=? AND request_id=?',(mid,request_id)).fetchone()
            if old:
                if old['snapshot_id']!=sid:raise MeetingError(409,'总结请求标识与原文版本冲突')
                return self.summary_row(old)
            snap=db.execute('SELECT * FROM snapshots WHERE id=? AND meeting_id=?',(sid,mid)).fetchone()
            if snap is None or meeting['sealed_snapshot']!=sid or payload.get('contentHash')!=snap['hash']:
                raise MeetingError(409,'请先完整同步并确认当前原文')
            ident=uuid.uuid4().hex
            db.execute('INSERT INTO summaries(id,meeting_id,snapshot_id,request_id,config,state,created_ms) VALUES(?,?,?,?,?,?,?)',
                       (ident,mid,sid,request_id,config,'queued',int(time.time()*1000)))
            return self.summary_row(db.execute('SELECT * FROM summaries WHERE id=?',(ident,)).fetchone())
    @staticmethod
    def summary_row(row):return dict(id=row['id'],sourceSnapshotId=row['snapshot_id'],state=row['state'],
                                     content=json.loads(row['body']) if row['body'] else None,error=row['error'])
    def get_summary(self,owner,mid,ident):
        with self.connection() as db:
            self.owned(db,owner,mid)
            row=db.execute('SELECT * FROM summaries WHERE meeting_id=? AND id=?',(mid,identifier(ident))).fetchone()
            if row is None:raise MeetingError(404,'未找到总结任务')
            return self.summary_row(row)
    def annotations(self,owner,mid,payload):
        notes=payload.get('notes',[]);stars=payload.get('bookmarks',[])
        if not isinstance(notes,list) or len(notes)>1000 or not isinstance(stars,list) or len(stars)>10000:raise MeetingError(400,'笔记或标星格式有误')
        if any(not isinstance(n,dict) for n in notes):raise MeetingError(400,'笔记格式有误')
        normalized=[dict(id=identifier(n.get('id')),text=text(n.get('text'),20000)) for n in notes]
        if len({n['id'] for n in normalized})!=len(normalized):raise MeetingError(400,'笔记标识重复')
        base=integer(payload.get('baseAnnotationRevision'))
        def apply(db):
            self.owned(db,owner,mid);valid={s['id'] for s in self.get_segments(db,mid)}
            if any(identifier(s) not in valid for s in stars):raise MeetingError(400,'标星引用未知原文')
            old=db.execute('SELECT body FROM annotations WHERE meeting_id=? AND actor=?',(mid,owner)).fetchone()
            revision=json.loads(old[0]).get('revision',0) if old else 0
            if revision!=base:raise MeetingError(409,'个人笔记版本冲突，已保留双方内容')
            db.execute('INSERT INTO annotations VALUES(?,?,?) ON CONFLICT(meeting_id,actor) DO UPDATE SET body=excluded.body',
                       (mid,owner,canonical(dict(notes=normalized,bookmarks=stars,revision=revision+1))))
            return dict(saved=True,annotationRevision=revision+1)
        return self.transaction(owner,payload.get('operationId'),dict(meetingId=mid,action='annotations',payload=payload),apply)
