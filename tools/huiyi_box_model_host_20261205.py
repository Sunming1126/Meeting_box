"""Isolated box LLM host for the original HuiYi Android client; no ASR here."""
import hashlib
import json
import shutil
import subprocess
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT=Path('/home/sinz/huiyi-repro-20261205')
NAME='rk3588-huiyi-repro'
CONTEXT=4096
MODELS=[
 {'id':'qwen08','name':'qwen3.5-0.8b','path':'/home/sinz/model-comparison-20261204/models/qwen3.5-0.8b_w8a8_rk3588.rkllm','sha':'ba85edac97e8f4ed2cdf0d94a3744b5609385b4706c45677f55cdaeb465ce054'},
 {'id':'qwen2b','name':'qwen3.5-2b','path':'/home/sinz/rkllm-qwen35/models/qwen3.5-2b_w8a8_rk3588.rkllm','sha':'db51bb3bf432441c9efa21c34d5431a8b32c8d7eea59d28d5ebeef71c65b18ff'},
 {'id':'qwen317b','name':'qwen3-1.7b','path':'/home/sinz/qwen25-qwen3-test-20261205/models/Qwen3-1.7B_RK3588_w8a8.rkllm','sha':'384294b54bf68b61590c4d818c33e27d67dbeced51fb9f1f93014f0ad06d2545'},
 {'id':'qwen253b','name':'qwen2.5-3b-instruct','path':'/home/sinz/qwen25-qwen3-test-20261205/models/Qwen2.5-3B-Instruct_RK3588_w8a8.rkllm','sha':'054a4ac54ea7d483ac17431df5286eb6b2a81d351fbb44b55dc4491f71a7ea46'},
 {'id':'deepseek15','name':'deepseek-r1-distill-qwen-1.5b','path':'/home/sinz/model-comparison-20261204/models/DeepSeek-R1-Distill-Qwen-1.5B_RK3588_w8a8.rkllm','sha':'d00038d619c1905ac66ab5d499019d80889d37cc1f81be491cc503e284950c2d'},
]
LOCK=threading.Lock()
STATE={'model':None,'context':CONTEXT,'production_started':False}

def call(*a,**kw):return subprocess.run(a,check=True,text=True,**kw)
def clean():
    ids=subprocess.check_output(['docker','ps','-aq','--filter','name=^'+NAME+'$'],text=True).strip()
    if ids:
        folder=ROOT/(STATE.get('model') or 'startup');folder.mkdir(exist_ok=True)
        with (folder/'container.log').open('w') as f:subprocess.run(['docker','logs',NAME],stdout=f,stderr=subprocess.STDOUT)
        subprocess.run(['docker','stop','-t','30',NAME]);subprocess.run(['docker','rm',NAME])
    STATE['model']=None

def load(ident):
    m=next(m for m in MODELS if m['id']==ident)
    clean()
    assert subprocess.check_output(['docker','ps','-q'],text=True).strip()=='','Do not interfere with other running containers'
    assert shutil.disk_usage(ROOT).free>1024**3
    path=Path(m['path'])
    with path.open('rb') as f:assert hashlib.file_digest(f,'sha256').hexdigest()==m['sha']
    folder=ROOT/ident;folder.mkdir(exist_ok=True)
    source=(ROOT/'server-base.py').read_text()
    source=source.replace("MODEL_NAME = 'qwen3.5-2b'",'MODEL_NAME = '+repr(m['name']))
    source=source.replace('models/qwen3.5-2b_w8a8_rk3588.rkllm','models/'+path.name)
    source=source.replace('READY: Qwen3.5-2B','READY: '+m['name'])
    # HuiYi intentionally omits max_tokens. Give this isolated backend an explicit,
    # documented default; do not inject max_tokens into HuiYi's original request.
    source=source.replace("data.get('max_tokens', 512)","data.get('max_tokens', 1536)")
    source=source.replace('if not 1 <= limit <= 1024:','if not 1 <= limit <= 1536:')
    source=source.replace("finish = 'length' if usage['completion_tokens'] >= limit else 'stop'","finish = 'length' if usage['completion_tokens'] >= limit - 1 else 'stop'")
    if ident=='qwen253b':
        suffix=r"    prompt += '<think>\n' if thinking else '<think>\n\n</think>\n\n'"
        assert suffix in source;source=source.replace(suffix,'    # Qwen2.5 standard ChatML.')
    if ident=='deepseek15':
        a,b=source.index('def format_messages('),source.index('def initialize(')
        source=source[:a]+'''def format_messages(messages, thinking=False):
    text = '\\n\\n'.join(m['content'] for m in messages)
    return '<｜begin▁of▁sentence｜><｜User｜>' + text + '<｜Assistant｜><think>\\n'

'''+source[b:]
    if ident=='deepseek15':
        final_content = "'content': ''.join(output)"
        assert final_content in source
        source=source.replace(final_content, "'content': (''.join(output).split('</think>',1)[1] if '</think>' in ''.join(output) else '')")
    import ast;ast.parse(source);(folder/'server.py').write_text(source)
    cmd=['docker','run','-d','--name',NAME,'--network','host','--device','/dev/dri:/dev/dri','--security-opt','no-new-privileges:true','--log-opt','max-size=5m','-e','PORT=8180','-e','RKLLM_CONTEXT=4096','-v',str(path.parent)+':/app/llm/models:ro','-v',str(folder/'server.py')+':/app/llm/server.py:ro']
    if ident=='deepseek15':cmd+=['-v','/home/sinz/prompt-matrix-20261205/libchatbridge-special.so:/app/llm/lib/libchatbridge.so:ro']
    cmd+=['--entrypoint','/opt/venv/bin/python','rk3588-meeting:1.0','/app/llm/server.py']
    STATE['model']=ident
    call(*cmd)
    for _ in range(120):
        try:
            with urllib.request.urlopen('http://127.0.0.1:8180/health',timeout=2) as r:health=json.load(r)
            STATE.update(health=health,loaded_monotonic=time.monotonic());return dict(STATE)
        except Exception:
            if subprocess.check_output(['docker','inspect','-f','{{.State.Running}}',NAME],text=True).strip()!='true':raise RuntimeError('LLM container failed to load')
            time.sleep(1)
    raise TimeoutError('LLM initialization timeout')

class Handler(BaseHTTPRequestHandler):
    def send(self,value,status=200):
        raw=json.dumps(value,ensure_ascii=False).encode();self.send_response(status);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(raw)));self.end_headers();self.wfile.write(raw)
    def do_GET(self):self.send(dict(STATE))
    def do_POST(self):
        try:
            data=json.loads(self.rfile.read(int(self.headers.get('Content-Length','0'))))
            with LOCK:
                if self.path=='/load':result=load(data['model'])
                elif self.path=='/stop':clean();result=dict(STATE)
                else:raise ValueError('Unknown command')
            self.send(result)
        except Exception as e:self.send({'error':str(e),'state':STATE},500)

if __name__=='__main__':
    ROOT.mkdir(exist_ok=True)
    assert not subprocess.check_output(['docker','ps','-q'],text=True).strip()
    call('docker','cp','rk3588-meeting:/app/llm/server.py',str(ROOT/'server-base.py'))
    try:
        print('READY model control on box loopback 8194',flush=True)
        ThreadingHTTPServer(('127.0.0.1',8194),Handler).serve_forever()
    finally:clean()
