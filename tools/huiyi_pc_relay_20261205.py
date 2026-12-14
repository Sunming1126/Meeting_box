"""Loopback-only relay logging synthetic HuiYi requests/responses for comparison."""
import json
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]/'tests/huiyi'
ROOT.mkdir(exist_ok=True);(ROOT/'requests').mkdir(exist_ok=True)
LOCK=threading.Lock();COUNT=0
class Handler(BaseHTTPRequestHandler):
    def log_message(self,*a):pass
    def do_GET(self):self.forward()
    def do_POST(self):self.forward()
    def forward(self):
        global COUNT
        raw=self.rfile.read(int(self.headers.get('Content-Length','0'))) if self.command=='POST' else None
        headers={'Content-Type':'application/json'}
        request=urllib.request.Request('http://127.0.0.1:18180'+self.path,raw,headers,method=self.command)
        label=json.loads((ROOT/'active-case.json').read_text(encoding='utf-8')) if (ROOT/'active-case.json').exists() else {}
        started=time.monotonic();status=200
        try:
            with urllib.request.urlopen(request,timeout=600) as r:body=r.read();status=r.status
        except urllib.error.HTTPError as e:body=e.read();status=e.code
        except Exception as e:body=json.dumps({'error':{'message':str(e)}}).encode();status=502
        if self.command=='POST':
            with LOCK:COUNT+=1;index=COUNT
            result={'label':label,'path':self.path,'wall_seconds':time.monotonic()-started,'http_status':status,'request':json.loads(raw),'response':json.loads(body)}
            target=ROOT/'requests'/f'{time.time_ns()}-{index:03d}.json'
            target.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
            print(json.dumps({'saved':target.name,'label':label,'seconds':result['wall_seconds'],'status':status},ensure_ascii=False),flush=True)
        try:
            self.send_response(status);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)
        except (BrokenPipeError,ConnectionResetError,ConnectionAbortedError):pass

if __name__=='__main__':
    print('READY emulator API: http://10.0.2.2:18181/v1 (PC loopback only)',flush=True)
    ThreadingHTTPServer(('127.0.0.1',18181),Handler).serve_forever()
