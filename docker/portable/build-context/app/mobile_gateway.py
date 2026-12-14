"""Authenticated mobile entry for the local meeting service."""
import hashlib
import hmac
import json
import os
import re
import secrets
import socket
import shutil
import sqlite3
import struct
import threading
import urllib.error
import urllib.request
from urllib.parse import parse_qs, urlsplit
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from group_meetings import GroupError, Groups, ROOM
from group_audio import GroupAudio
from meeting_v2.services.meeting_service import MeetingService
from meeting_v2.routes.meeting_routes import public_route,private_route
from meeting_v2.domain.contracts import MeetingError

UPSTREAM = 'http://127.0.0.1:8090'
DOCKER_DATA = Path('/app/meeting/data')
DATA = Path(os.environ.get('MEETING_MOBILE_DATA',
    (DOCKER_DATA if DOCKER_DATA.is_dir() else Path(__file__).resolve().parent / 'data') / 'mobile'))
AUTH_LOCK = threading.Lock()
CHUNK_LOCK = threading.Lock()
MEETING = re.compile(r'/api/meetings/([a-f0-9]{32})(?:/(chunk|finish|summary|audio))?')
groups = None
meeting_v2 = None
group_audio = GroupAudio()


def database():
    db = sqlite3.connect(DATA / 'accounts.sqlite3')
    db.execute('PRAGMA foreign_keys = ON')
    return db


def initialize():
    global meeting_v2
    DATA.mkdir(mode=0o700, parents=True, exist_ok=True)
    with closing(database()) as db:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS accounts (
                name TEXT PRIMARY KEY, salt BLOB NOT NULL, password BLOB NOT NULL
            );
            CREATE TABLE IF NOT EXISTS sessions (
                digest BLOB PRIMARY KEY, account TEXT NOT NULL REFERENCES accounts(name)
            );
            CREATE TABLE IF NOT EXISTS meetings (
                id TEXT PRIMARY KEY, account TEXT NOT NULL REFERENCES accounts(name),
                committed INTEGER NOT NULL DEFAULT 0
            );
        """)
    if meeting_v2 is None:
        meeting_v2 = MeetingService(DATA / 'v2')


def digest(token):
    return hashlib.sha256(token.encode()).digest()


def box_status():
    memory = {}
    for line in Path('/proc/meminfo').read_text().splitlines():
        key, value = line.split(':', 1)
        if key in ('MemTotal', 'MemAvailable'):
            memory[key] = int(value.split()[0]) * 1024
    disk = shutil.disk_usage(DATA)
    return dict(memory_total=memory['MemTotal'], memory_available=memory['MemAvailable'],
                disk_total=disk.total, disk_free=disk.free,
                uptime_seconds=int(float(Path('/proc/uptime').read_text().split()[0])))


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def reply(self, status, body):
        raw = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(raw)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(raw)

    def login(self, db, raw):
        data = json.loads(raw)
        name, password = data.get('account'), data.get('password')
        if not isinstance(name, str) or not isinstance(password, str):
            return self.reply(400, {'error': '请输入账号和密码'})
        name = name.strip().casefold()
        if not 1 <= len(name) <= 64 or not all(c.isalnum() or c in '._-@' for c in name):
            return self.reply(400, {'error': '账号支持字母、数字及 . _ - @'})
        if not 6 <= len(password) <= 128:
            return self.reply(400, {'error': '密码需为 6 至 128 个字符'})
        display_name = data.get('name', '')
        if not isinstance(display_name, str) or len(display_name.strip()) > 40:
            return self.reply(400, {'error': '姓名最多 40 个字符'})
        with AUTH_LOCK, db:
            row = db.execute('SELECT salt, password FROM accounts WHERE name=?', (name,)).fetchone()
            salt = row[0] if row else secrets.token_bytes(16)
            hashed = hashlib.scrypt(password.encode(), salt=salt, n=16384, r=8, p=1)
            if row and not hmac.compare_digest(row[1], hashed):
                return self.reply(401, {'error': '密码错误'})
            if not row:
                db.execute('INSERT INTO accounts (name,salt,password) VALUES (?, ?, ?)', (name, salt, hashed))
                if display_name.strip():
                    db.execute('INSERT INTO account_profiles VALUES (?,?)', (name, display_name.strip()))
            profile = db.execute('SELECT display_name FROM group_account_names WHERE name=?', (name,)).fetchone()[0]
            token = secrets.token_urlsafe(32)
            db.execute('INSERT INTO sessions VALUES (?, ?)', (digest(token), name))
        self.reply(200, {'account': name, 'token': token, 'name': profile or name,
                         'created': row is None})

    def upstream(self, body=None):
        req = urllib.request.Request(UPSTREAM + self.path, data=body, method=self.command,
            headers={'Content-Type': self.headers.get('Content-Type', 'application/json'),
                     'X-Sequence': self.headers.get('X-Sequence', '-1')})
        with urllib.request.urlopen(req, timeout=40) as response:
            return response.status, json.load(response)

    def audio(self, ident, committed):
        folder = DATA / ident
        paths = [folder / f'{seq}.pcm' for seq in range(committed)]
        if not paths:
            return self.reply(404, {'error': '此会议没有原始录音'})
        size = sum(p.stat().st_size for p in paths)
        header = struct.pack('<4sI4s4sIHHIIHH4sI', b'RIFF', 36 + size, b'WAVE',
            b'fmt ', 16, 1, 1, 16000, 32000, 2, 16, b'data', size)
        self.send_response(200)
        self.send_header('Content-Type', 'audio/wav')
        self.send_header('Content-Length', str(len(header) + size))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(header)
        for path in paths:
            with path.open('rb') as pcm:
                shutil.copyfileobj(pcm, self.wfile)

    def chunk(self, db, ident, committed, raw):
        seq = int(self.headers.get('X-Sequence', '-1'))
        if not 0 <= seq <= committed or not raw or len(raw) % 2:
            return self.reply(400, {'error': '录音格式或片段顺序有误'})
        folder = DATA / ident
        folder.mkdir(mode=0o700, exist_ok=True)
        path = folder / f'{seq}.pcm'
        if path.exists() and path.read_bytes() != raw:
            return self.reply(409, {'error': '录音片段与原上传内容不一致'})
        if not path.exists():
            temp = path.with_suffix('.tmp')
            with temp.open('wb') as file:
                file.write(raw)
                file.flush()
                os.fsync(file.fileno())
            temp.replace(path)
        status, doc = self.upstream(raw)
        with db:
            db.execute('UPDATE meetings SET committed=? WHERE id=?', (doc['next_seq'], ident))
        self.reply(status, doc)

    def dispatch(self):
        self.connection.settimeout(45)
        if self.headers.get('Origin'):
            return self.reply(403, {'error': '此接口仅供会议 App 使用'})
        post = self.command == 'POST'
        if self.headers.get('Transfer-Encoding'):
            return self.reply(411, {'error': '请求必须提供 Content-Length'})
        size = int(self.headers.get('Content-Length', '0'))
        if not 0 <= size <= (4096 if self.path == '/api/account' else 160000):
            return self.reply(413, {'error': '请求过大'})
        body = self.rfile.read(size) if post else None
        if meeting_v2 is not None and public_route(meeting_v2,self):
            return
        if self.path == '/health' and not post:
            status, health = self.upstream()
            return self.reply(status, dict(health, service='rk3588-meeting', auth_required=True,
                                          groups=True, group_audio_ws=True, group_audio_fallback=True))
        with closing(database()) as db:
            if self.path == '/api/account' and post:
                return self.login(db, body)
            token = self.headers.get('Authorization', '').removeprefix('Bearer ')
            row = db.execute('SELECT account FROM sessions WHERE digest=?', (digest(token),)).fetchone()
            if not row:
                return self.reply(401, {'error': '请先登录'})
            account = row[0]
            if meeting_v2 is not None and private_route(meeting_v2,self,account,body):
                return
            if self.path == '/api/account' and not post:
                name = db.execute('SELECT display_name FROM group_account_names WHERE name=?', (account,)).fetchone()[0]
                return self.reply(200, {'account': account, 'name': name or account})
            if self.path == '/api/logout' and post:
                with db:
                    db.execute('DELETE FROM sessions WHERE digest=?', (digest(token),))
                return self.reply(200, {})
            if self.path == '/api/box' and not post:
                return self.reply(200, box_status())
            if self.path == '/api/organizations' and not post:
                return self.reply(200, groups.organization(db,account))
            if self.path in ('/api/organizations', '/api/organizations/join') and post:
                return self.reply(200, groups.change_organization(db,account,json.loads(body),
                                  self.path.endswith('/join')))
            if self.path == '/api/groups':
                if post:
                    return self.reply(201, groups.create(db,account,json.loads(body)))
                return self.reply(200, groups.inbox(db,account))
            target = urlsplit(self.path)
            group = ROOM.fullmatch(target.path)
            if group:
                ident, action = group.groups()
                query = parse_qs(target.query)
                if not post and action == 'live':
                    return group_audio.upgrade(self,db,groups,ident,account)
                if not post and action is None:
                    cursor = int(query.get('cursor', ['0'])[0])
                    return self.reply(200, groups.room(db,ident,account,cursor,'cursor' in query))
                if not post and action == 'audio':
                    return groups.audio(self,db,ident,account,query.get('account',[''])[0])
                if post and action == 'chunk':
                    sequence = int(self.headers.get('X-Sequence','-1'))
                    result = groups.chunk(db,ident,account,sequence,body)
                    if result.pop('committed'):
                        archive_only = self.headers.get('X-Archive-Only') == '1'
                        if not archive_only or not group_audio.received_live_recently(ident,account):
                            group_audio.publish(db,ident,account,body)
                    return self.reply(200, result)
                if post and action in ('accept','leave','remove','end','mic','seal'):
                    change = json.loads(body)
                    room = groups.change_room(db,ident,account,action,change)
                    if action == 'leave':
                        group_audio.disconnect(ident, account)
                    if action == 'remove':
                        group_audio.disconnect(ident, change['account'])
                    return self.reply(200, room)
            if self.path == '/api/meetings':
                status, doc = self.upstream(body)
                if post:
                    with db:
                        db.execute('INSERT INTO meetings (id, account) VALUES (?, ?)', (doc['id'], account))
                else:
                    owned = {ident for ident, in db.execute('SELECT id FROM meetings WHERE account=?', (account,))}
                    doc = [meeting for meeting in doc if meeting['id'] in owned]
                return self.reply(status, doc)
            match = MEETING.fullmatch(self.path)
            if match:
                ident, action = match.groups()
                owned = db.execute('SELECT committed FROM meetings WHERE id=? AND account=?',
                                   (ident, account)).fetchone()
                if owned:
                    if not post and action == 'audio':
                        return self.audio(ident, owned[0])
                    if post and action == 'chunk':
                        with CHUNK_LOCK:
                            committed = db.execute('SELECT committed FROM meetings WHERE id=?',
                                                   (ident,)).fetchone()[0]
                            return self.chunk(db, ident, committed, body)
                    if (not post and action is None) or (post and action in ('finish', 'summary')):
                        status, doc = self.upstream(body)
                        return self.reply(status, dict(doc, has_audio=owned[0] > 0))
        self.reply(404, {'error': '未找到接口或会议'})

    def handle_request(self):
        try:
            self.dispatch()
        except urllib.error.HTTPError as error:
            self.reply(error.code, json.load(error))
        except (GroupError,MeetingError) as error:
            self.reply(error.status, {'error': str(error)})
        except (BrokenPipeError, ConnectionResetError):
            pass
        except (ValueError, TypeError, AttributeError):
            self.reply(400, {'error': '请求格式有误'})
        except (OSError, sqlite3.Error):
            self.reply(503, {'error': '盒子暂不可用，请稍后重试'})

    do_GET = handle_request
    do_POST = handle_request


def start_discovery(port, discovery_port=8092):
    listener = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        listener.bind(('0.0.0.0', discovery_port))
    except OSError:
        listener.close()
        raise

    def listen():
        with listener:
            while True:
                try:
                    packet, sender = listener.recvfrom(64)
                    if len(packet) != 26 or not packet.startswith(b'RKBOX?1:'):
                        continue
                    listener.sendto(b'RKBOX!1:' + packet[8:24] + struct.pack('!H', port), sender)
                except OSError:
                    continue

    threading.Thread(target=listen, daemon=True, name='box-discovery').start()


if __name__ == '__main__':
    initialize()
    groups = Groups(DATA, database, UPSTREAM)
    port = int(os.environ.get('MEETING_MOBILE_PORT', '8091'))
    with ThreadingHTTPServer(('0.0.0.0', port), Handler) as server:
        try:
            start_discovery(server.server_port, int(os.environ.get('MEETING_DISCOVERY_PORT', '8092')))
        except OSError as error:
            print(f'LAN discovery is unavailable: {error}', flush=True)
        server.serve_forever()
