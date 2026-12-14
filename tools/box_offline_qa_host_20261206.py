"""Isolated v2 gateway and retained 2B NPU, never the production data/service."""
import json
import shutil
import threading
import time
from contextlib import closing
from http.server import ThreadingHTTPServer
from pathlib import Path
import huiyi_box_model_host_20261205 as model
import mobile_gateway as gateway
from meeting_v2.services.meeting_service import MeetingService
from meeting_v2.summaries.llm_adapter import LocalModelAdapter

ROOT=Path('/home/sinz/mobile-offline-qa-20261206')
(ROOT/'stop-request').unlink(missing_ok=True)
model.ROOT=ROOT/'llm';model.ROOT.mkdir(exist_ok=True)
model.NAME='rk3588-mobile-offline-qa'
shutil.copyfile('/home/sinz/huiyi-repro-20261205/server-base.py',model.ROOT/'server-base.py')
try:
    print(json.dumps(model.load('qwen2b')),flush=True)
    gateway.DATA=ROOT/'data';gateway.initialize();gateway.meeting_v2.close()
    gateway.meeting_v2=MeetingService(gateway.DATA/'v2',llm=LocalModelAdapter('http://127.0.0.1:8180'),model_root='/home/sinz/meeting-app/models')
    # Synthetic, isolated QA-only account. Never copied into product settings.
    with closing(gateway.database()) as db,db:
        db.execute('INSERT OR IGNORE INTO accounts VALUES(?,?,?)',('offline_qa',b'qa',b'qa'))
        db.execute('INSERT OR IGNORE INTO sessions VALUES(?,?)',(gateway.digest('offline-qa-only-20261206'),'offline_qa'))
    server=ThreadingHTTPServer(('127.0.0.1',8196),gateway.Handler)
    threading.Thread(target=server.serve_forever,daemon=True).start()
    print('MOBILE_BOX_QA_READY',flush=True)
    started=time.monotonic()
    while not (ROOT/'stop-request').exists() and time.monotonic()-started<3600:time.sleep(.5)
    server.shutdown();server.server_close();gateway.meeting_v2.close()
finally:model.clean()
