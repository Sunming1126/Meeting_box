"""Bounded WebSocket relay for live PCM. Recording is committed by the chunk API."""
import base64
import hashlib
import queue
import socket
import sqlite3
import struct
import threading
import time

from group_meetings import GroupError

LIVE_FRAME_BYTES = 3200  # 100 ms of 16 kHz mono PCM16
GUID = '258EAFA5-E914-47DA-95CA-C5AB0DC85B11'
LIVE_RECENT_SECONDS = 1.2


class ProtocolError(Exception):
    pass


class AudioPeer:
    def __init__(self, handler):
        self.handler = handler
        self.lock = threading.Lock()
        self.closed = threading.Event()
        self.audio = queue.Queue(maxsize=16)

    def send(self, opcode, data):
        if len(data) < 126:
            header = bytes((128 | opcode, len(data)))
        else:
            header = struct.pack('!BBH', 128 | opcode, 126, len(data))
        with self.lock:
            if not self.closed.is_set():
                self.handler.connection.sendall(header + data)

    def close(self):
        self.closed.set()
        try:
            self.handler.connection.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass

    def enqueue(self, data):
        try:
            self.audio.put_nowait((time.monotonic(), data))
        except queue.Full:
            # A receiver that falls behind reconnects at the live edge.
            self.close()

    def write_audio(self):
        try:
            while not self.closed.is_set():
                try:
                    created, data = self.audio.get(timeout=.2)
                except queue.Empty:
                    continue
                if time.monotonic() - created < .25:
                    self.send(2, data)
        except OSError:
            self.close()

    def read(self):
        def read_exact(size):
            data = self.handler.rfile.read(size)
            if len(data) != size:
                raise EOFError
            return data

        flags, length = read_exact(2)
        opcode = flags & 15
        if flags & 0xf0 != 0x80 or not length & 0x80 or opcode not in (2, 8, 9, 10):
            raise ProtocolError
        length &= 127
        if opcode >= 8 and length >= 126:
            raise ProtocolError
        if length == 126:
            length = struct.unpack('!H', read_exact(2))[0]
        if length > LIVE_FRAME_BYTES:
            raise ProtocolError
        mask = read_exact(4)
        data = bytes(value ^ mask[i % 4] for i, value in enumerate(read_exact(length)))
        return opcode, data


class GroupAudio:
    def __init__(self):
        self.peers = {}
        self.last_live = {}
        self.lock = threading.Lock()

    def received_live_recently(self, room, account):
        now = time.monotonic()
        with self.lock:
            expired = [key for key, at in self.last_live.items() if now - at >= LIVE_RECENT_SECONDS]
            for key in expired:
                self.last_live.pop(key, None)
            return (room, account) in self.last_live

    def publish(self, db, room, account, pcm, *, live=False):
        present = {name for name, in db.execute(
            "SELECT m.account FROM group_members m JOIN group_rooms r ON m.room=r.id "
            "WHERE m.room=? AND m.state='present' AND r.state='active'", (room,))}
        if account not in present:
            return False
        name = account.encode()
        payload = struct.pack('!H', len(name)) + name + pcm
        with self.lock:
            if live:
                self.last_live[(room, account)] = time.monotonic()
            recipients = [self.peers.get((room, name)) for name in present if name != account]
        for recipient in recipients:
            if recipient:
                recipient.enqueue(payload)
        return True

    def disconnect(self, room, account):
        with self.lock:
            peer = self.peers.pop((room, account), None)
        if peer:
            peer.close()

    def upgrade(self, handler, db, groups, room, account):
        membership = groups.record(db, room, account)
        if membership[3] != 'active' or membership[6] != 'present':
            raise GroupError(403, '请先加入小组会议')
        key = handler.headers.get('Sec-WebSocket-Key', '')
        connection = handler.headers.get('Connection', '').lower().replace(' ', '').split(',')
        if (handler.headers.get('Upgrade', '').lower() != 'websocket' or 'upgrade' not in connection
                or handler.headers.get('Sec-WebSocket-Version') != '13'
                or len(base64.b64decode(key, validate=True)) != 16):
            raise GroupError(400, 'WebSocket 握手无效')
        accept = base64.b64encode(hashlib.sha1((key + GUID).encode()).digest()).decode()
        handler.protocol_version = 'HTTP/1.1'
        handler.send_response_only(101)
        handler.send_header('Upgrade', 'websocket')
        handler.send_header('Connection', 'Upgrade')
        handler.send_header('Sec-WebSocket-Accept', accept)
        handler.end_headers()
        handler.close_connection = True
        handler.connection.settimeout(20)
        handler.connection.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        peer = AudioPeer(handler)
        with self.lock:
            previous = self.peers.get((room, account))
            self.peers[(room, account)] = peer
        if previous:
            previous.close()
        threading.Thread(target=peer.write_audio, daemon=True).start()
        try:
            while not peer.closed.is_set():
                opcode, pcm = peer.read()
                if opcode == 8:
                    peer.send(8, pcm[:125])
                    break
                if opcode == 9:
                    peer.send(10, pcm)
                if opcode == 2:
                    if len(pcm) < 2 or len(pcm) % 2:
                        raise ProtocolError
                    if not self.publish(db, room, account, pcm, live=True):
                        break
        except ProtocolError:
            try:
                peer.send(8, struct.pack('!H', 1002))
            except OSError:
                pass
        except (EOFError, OSError, sqlite3.Error):
            pass
        finally:
            with self.lock:
                if self.peers.get((room, account)) is peer:
                    self.peers.pop((room, account))
            peer.close()
