"""Local, single-inference RK3588 chat service using the official RKLLM runtime."""
import codecs
import ctypes as C
import json
import math
import os
from pathlib import Path
import queue
import signal
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = Path(__file__).resolve().parent
MODEL_NAME = 'qwen3.5-2b'
CONTEXT = int(os.getenv('RKLLM_CONTEXT', '16384'))
MODEL_PATH = ROOT / 'models/qwen3.5-2b_w8a8_rk3588.rkllm'
LOCK = threading.Lock()
LAST_METRICS = {}
CALLBACK = C.CFUNCTYPE(None, C.c_char_p, C.c_int, C.c_float, C.c_int, C.c_float, C.c_int, C.c_float)
LIB = None

def format_messages(messages, thinking=False):
    if not isinstance(messages, list) or not messages or len(messages) > 80:
        raise ValueError('messages 必须是非空列表，最多 80 条。')
    rendered = []
    for index, item in enumerate(messages):
        if not isinstance(item, dict):
            raise ValueError('消息格式错误。')
        role, content = item.get('role'), item.get('content')
        if role not in ('system', 'user', 'assistant') or not isinstance(content, str):
            raise ValueError('当前服务支持 system、user、assistant 三种角色的纯文本消息。')
        if role == 'system' and index != 0:
            raise ValueError('system 消息必须位于开头。')
        content = content.strip()
        if role == 'assistant' and '</think>' in content:
            content = content.split('</think>', 1)[1].lstrip()
        rendered.append(f'<|im_start|>{role}\n{content}<|im_end|>\n')
    if messages[-1].get('role') != 'user':
        raise ValueError('最后一条消息必须是 user。')
    prompt = ''.join(rendered) + '<|im_start|>assistant\n'
    prompt += '<think>\n' if thinking else '<think>\n\n</think>\n\n'
    # This is a transport byte bound; RKLLM enforces the actual token window.
    if len(prompt.encode('utf-8')) > CONTEXT * 8:
        raise ValueError(f'请求文本过长，请缩短或通过会议分块总结入口处理。当前运行窗口为 {CONTEXT} token（含输入与输出）。')
    return prompt

def initialize():
    global LIB
    LIB = C.CDLL(str(ROOT / 'lib/libchatbridge.so'))
    LIB.bridge_init.argtypes = [C.c_char_p, C.c_int]
    LIB.bridge_init.restype = C.c_int
    LIB.bridge_run.argtypes = [C.c_char_p, C.c_int, C.c_int, C.c_float, CALLBACK]
    LIB.bridge_run.restype = C.c_int
    LIB.bridge_abort.argtypes = []
    LIB.bridge_abort.restype = C.c_int
    LIB.bridge_destroy.argtypes = []
    LIB.bridge_destroy.restype = None
    result = LIB.bridge_init(os.fsencode(MODEL_PATH), CONTEXT)
    if result:
        raise RuntimeError(f'RKLLM initialization failed: {result}')
    print('READY: Qwen3.5-2B / RK3588 NPU / context=' + str(CONTEXT), flush=True)

def infer(prompt, limit, thinking, temperature, events):
    started = time.monotonic()
    decoder = codecs.getincrementaldecoder('utf-8')('replace')
    state = {'first_token_s': None, 'failed': False, 'perf': {}}

    @CALLBACK
    def callback(text, phase, prefill_ms, input_tokens, generate_ms, output_tokens, memory_mb):
        if phase in (0, 1) and text:
            piece = decoder.decode(text)
            if piece:
                if state['first_token_s'] is None:
                    state['first_token_s'] = time.monotonic() - started
                events.put(('text', piece))
        elif phase == 3:
            state['failed'] = True
        if phase == 2:
            state['perf'] = {'prefill_ms': prefill_ms, 'prompt_tokens': input_tokens,
                             'generate_ms': generate_ms, 'completion_tokens': output_tokens,
                             'memory_mb': memory_mb}
    try:
        result = LIB.bridge_run(prompt.encode('utf-8'), limit, int(thinking), temperature, callback)
        remainder = decoder.decode(b'', final=True)
        if remainder:
            events.put(('text', remainder))
        if result or state['failed']:
            events.put(('error', f'模型推理失败（{result}）。请缩短问题或新建对话后重试。'))
        else:
            perf = state['perf']
            perf['first_token_s'] = state['first_token_s']
            perf['total_s'] = time.monotonic() - started
            perf['tokens_per_second'] = (perf.get('completion_tokens', 0) * 1000 / perf['generate_ms']) if perf.get('generate_ms', 0) > 0 else None
            events.put(('metrics', perf))
    except Exception as error:
        events.put(('error', str(error)))
    finally:
        events.put(('done', None))

class Handler(BaseHTTPRequestHandler):
    server_version = 'RK3588Chat/1.0'

    def send_json(self, status, value):
        body = json.dumps(value, ensure_ascii=False).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(body)

    def error(self, status, message):
        self.send_json(status, {'error': {'message': message, 'type': 'invalid_request_error' if status < 500 else 'server_error'}})

    def do_GET(self):
        path = self.path.split('?', 1)[0]
        if path == '/':
            body = (ROOT / 'index.html').read_bytes()
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.end_headers()
            self.wfile.write(body)
        elif path in ('/health', '/api/status'):
            self.send_json(200, {'status': 'ready', 'model': MODEL_NAME, 'backend': 'RKLLM NPU',
                                 'context': CONTEXT, 'busy': LOCK.locked(), 'last_metrics': LAST_METRICS})
        elif path == '/v1/models':
            self.send_json(200, {'object': 'list', 'data': [{'id': MODEL_NAME, 'object': 'model', 'owned_by': 'local'}]})
        else:
            self.error(404, 'Not found')

    def do_POST(self):
        global LAST_METRICS
        if self.path != '/v1/chat/completions':
            return self.error(404, 'Not found')
        if self.headers.get('Content-Type', '').split(';')[0].strip() != 'application/json':
            return self.error(415, '请使用 application/json。')
        origin = self.headers.get('Origin')
        if origin and origin != 'http://' + self.headers.get('Host', ''):
            return self.error(403, '跨站请求已拒绝。')
        try:
            size = int(self.headers.get('Content-Length', '0'))
            if size <= 0 or size > max(65536, CONTEXT * 16):
                raise ValueError('请求大小超出当前服务限制，请缩短或分块处理。')
            data = json.loads(self.rfile.read(size))
            if not isinstance(data, dict):
                raise ValueError('请求必须是 JSON 对象。')
            thinking = data.get('enable_thinking', False)
            stream = data.get('stream', False)
            if not isinstance(thinking, bool) or not isinstance(stream, bool):
                raise ValueError('enable_thinking 和 stream 必须是布尔值。')
            limit = int(data.get('max_tokens', 512))
            if not 1 <= limit <= 1024:
                raise ValueError('max_tokens 范围为 1～1024。')
            temperature = float(data.get('temperature', 0.7))
            if not math.isfinite(temperature) or not 0 <= temperature <= 2:
                raise ValueError('temperature 范围为 0～2。')
            if data.get('tools'):
                raise ValueError('此服务暂未启用工具调用。')
            prompt = format_messages(data.get('messages'), thinking)
        except (ValueError, TypeError, OverflowError) as error:
            return self.error(400, str(error))
        if not LOCK.acquire(blocking=False):
            return self.error(503, '模型正在回答，请稍后再试。')
        events = queue.Queue()
        worker = threading.Thread(target=infer, args=(prompt, limit, thinking, temperature, events), daemon=True)
        request_id = 'chatcmpl-' + uuid.uuid4().hex[:24]
        created = int(time.time())
        output, metrics, failed = [], {}, None
        worker.start()

        def emit(value):
            self.wfile.write(('data: ' + (value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)) + '\n\n').encode('utf-8'))
            self.wfile.flush()

        def chunk(delta, finish=None):
            return {'id': request_id, 'object': 'chat.completion.chunk', 'created': created,
                    'model': MODEL_NAME, 'choices': [{'index': 0, 'delta': delta, 'finish_reason': finish}]}
        try:
            if stream:
                self.send_response(200)
                self.send_header('Content-Type', 'text/event-stream; charset=utf-8')
                self.send_header('Cache-Control', 'no-cache')
                self.send_header('Connection', 'close')
                self.end_headers()
                emit(chunk({'role': 'assistant'}))
            while True:
                try:
                    kind, value = events.get(timeout=5)
                except queue.Empty:
                    if stream:
                        self.wfile.write(b': working\n\n'); self.wfile.flush()
                    continue
                if kind == 'text':
                    output.append(value)
                    if stream: emit(chunk({'content': value}))
                elif kind == 'metrics': metrics = value
                elif kind == 'error': failed = value
                elif kind == 'done': break
            if failed:
                if stream: emit({'error': {'message': failed}}); emit('[DONE]')
                else: self.error(500, failed)
                return
            LAST_METRICS = metrics
            usage = {'prompt_tokens': metrics.get('prompt_tokens', 0), 'completion_tokens': metrics.get('completion_tokens', 0)}
            usage['total_tokens'] = sum(usage.values())
            finish = 'length' if usage['completion_tokens'] >= limit else 'stop'
            if stream:
                final = chunk({}, finish); final['usage'] = usage; final['metrics'] = metrics
                emit(final); emit('[DONE]')
            else:
                self.send_json(200, {'id': request_id, 'object': 'chat.completion', 'created': created,
                    'model': MODEL_NAME, 'choices': [{'index': 0, 'message': {'role': 'assistant', 'content': ''.join(output)}, 'finish_reason': finish}],
                    'usage': usage, 'metrics': metrics})
            print('INFERENCE ' + json.dumps(metrics), flush=True)
        except (BrokenPipeError, ConnectionResetError, TimeoutError):
            LIB.bridge_abort()
        finally:
            worker.join()
            LOCK.release()

if __name__ == '__main__':
    initialize()
    server = ThreadingHTTPServer(('127.0.0.1', int(os.getenv('PORT', '8080'))), Handler)
    def shutdown(signum, frame):
        LIB.bridge_abort()
        threading.Thread(target=server.shutdown, daemon=True).start()
    signal.signal(signal.SIGTERM, shutdown)
    signal.signal(signal.SIGINT, shutdown)
    try:
        server.serve_forever()
    finally:
        server.server_close()
        with LOCK: LIB.bridge_destroy()
