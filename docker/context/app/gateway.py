import os,json,hmac,urllib.request,urllib.error,subprocess,tempfile,threading
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from email.parser import BytesParser
from email.policy import default
KEY=Path('/run/secrets/api_key').read_text().strip()
if len(KEY)<24:raise RuntimeError('API key missing or too short')
ASR=threading.Lock()
class Handler(BaseHTTPRequestHandler):
 def log_message(self,*args):pass
 def send(self,status,data,mime='application/json'):
  raw=data if isinstance(data,bytes) else json.dumps(data,ensure_ascii=False).encode()
  self.send_response(status);self.send_header('Content-Type',mime);self.send_header('Content-Length',str(len(raw)));self.end_headers();self.wfile.write(raw)
 def error(self,status,message):self.send(status,{'error':{'message':message,'type':'invalid_request_error','param':None,'code':str(status)}})
 def do_GET(self):self.handle_api()
 def do_POST(self):self.handle_api()
 def handle_api(self):
  self.connection.settimeout(300)
  if not hmac.compare_digest(self.headers.get('Authorization',''),'Bearer '+KEY):return self.error(401,'Invalid API key')
  try:
   if self.command=='GET' and self.path=='/v1/models':return self.send(200,{'object':'list','data':[{'id':x,'object':'model','created':0,'owned_by':'local'} for x in ['qwen3.5-2b','sensevoice-small']]})
   n=int(self.headers.get('Content-Length','0'))
   if n<=0 or n>25*1024*1024:return self.error(413,'Maximum upload size is 25 MiB')
   if self.command!='POST':return self.error(404,'Unknown endpoint')
   if self.path=='/v1/chat/completions':
    if n>160000:return self.error(413,'Request too large')
    data=self.rfile.read(n);obj=json.loads(data)
    if obj.get('model')!='qwen3.5-2b':return self.error(404,'Unknown model')
    req=urllib.request.Request('http://127.0.0.1:8080'+self.path,data=data,headers={'Content-Type':'application/json'})
    with urllib.request.urlopen(req,timeout=300) as r:
     self.send_response(r.status);self.send_header('Content-Type',r.headers.get('Content-Type'));self.end_headers()
     while True:
      part=r.readline() if obj.get('stream') else r.read(65536)
      if not part:break
      self.wfile.write(part);self.wfile.flush()
    return
   if self.path!='/v1/audio/transcriptions':return self.error(404,'Unknown endpoint')
   if not ASR.acquire(False):return self.error(429,'Transcription busy, retry later')
   try:
    ct=self.headers.get('Content-Type','')
    if not ct.startswith('multipart/form-data'):return self.error(400,'Expected multipart/form-data')
    msg=BytesParser(policy=default).parsebytes(('Content-Type: '+ct+'\r\nMIME-Version: 1.0\r\n\r\n').encode()+self.rfile.read(n))
    fields={part.get_param('name',header='content-disposition'):part.get_payload(decode=True) for part in msg.iter_parts()}
    if fields.get('model')!=b'sensevoice-small':return self.error(404,'Unknown ASR model')
    fmt=fields.get('response_format',b'json').decode()
    if fmt not in ('json','text','verbose_json'):return self.error(400,'Supported response_format: json, text, verbose_json')
    if 'file' not in fields:return self.error(400,'Missing file')
    with tempfile.TemporaryDirectory() as d:
     src=Path(d)/'audio';dst=Path(d)/'audio.pcm';src.write_bytes(fields['file'])
     r=subprocess.run(['ffmpeg','-nostdin','-v','error','-protocol_whitelist','file,pipe','-i',str(src),'-t','601','-ac','1','-ar','16000','-f','s16le',str(dst)],capture_output=True,timeout=90)
     if r.returncode:return self.error(400,'Unsupported or invalid audio file')
     if dst.stat().st_size>19200000:return self.error(400,'Maximum audio duration is 10 minutes')
     req=urllib.request.Request('http://127.0.0.1:8090/internal/transcribe',data=dst.read_bytes(),headers={'Content-Type':'application/octet-stream'})
     with urllib.request.urlopen(req,timeout=300) as r:result=json.load(r)
    if fmt=='text':return self.send(200,result['text'].encode(),'text/plain; charset=utf-8')
    return self.send(200,result if fmt=='verbose_json' else {'text':result['text']})
   finally:ASR.release()
  except urllib.error.HTTPError as e:self.error(e.code,'Model service rejected request')
  except (ValueError,KeyError,UnicodeError):self.error(400,'Invalid request')
  except (BrokenPipeError,ConnectionResetError):pass
  except Exception:self.error(503,'Model service unavailable or timed out')
ThreadingHTTPServer(('0.0.0.0',8100),Handler).serve_forever()
