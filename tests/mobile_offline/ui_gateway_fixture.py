"""Real account/group/v2 protocol for Android UI QA; ASR/LLM are explicit fixtures.

Only listens on PC loopback. It never connects to or changes the production box.
"""
import sys
import tempfile
from pathlib import Path
from http.server import ThreadingHTTPServer

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'apps/meeting'))
import mobile_gateway as gateway
from group_meetings import Groups

def upstream(self, *args, **kwargs):
    if self.path == '/health':
        return 200, dict(status='ready')
    if self.path == '/api/meetings':
        return 200, []
    return 503, dict(error='ASR/LLM intentionally unavailable in UI protocol fixture')

if __name__ == '__main__':
    with tempfile.TemporaryDirectory(prefix='meeting-ui-protocol-') as data:
        gateway.DATA = Path(data)
        gateway.initialize()
        gateway.groups = Groups(gateway.DATA, gateway.database, 'http://127.0.0.1:1')
        gateway.Handler.upstream = upstream
        with ThreadingHTTPServer(('127.0.0.1', 18201), gateway.Handler) as server:
            print('UI_PROTOCOL_FIXTURE_READY 18201', flush=True)
            try:
                server.serve_forever()
            finally:
                gateway.meeting_v2.close()
