import json
from pathlib import Path
import time
import urllib.request
import urllib.error

BASE = 'http://127.0.0.1:8088'
HTTP = urllib.request.build_opener(urllib.request.ProxyHandler({}))
RESULTS = {}

def post(data):
    body = json.dumps(data, ensure_ascii=False).encode('utf-8')
    request = urllib.request.Request(BASE + '/v1/chat/completions', body, {'Content-Type': 'application/json'})
    return HTTP.open(request, timeout=180)

def chat(messages, limit=96):
    with post({'model':'qwen3.5-2b', 'messages':messages, 'max_tokens':limit, 'temperature':0.0}) as response:
        result = json.load(response)
    assert result['choices'][0]['message']['content'].strip(), result
    return result

RESULTS['health'] = json.load(HTTP.open(BASE + '/health', timeout=10))
assert RESULTS['health']['backend'] == 'RKLLM NPU'
RESULTS['basic'] = chat([{'role':'user','content':'请用中文列出本地运行语言模型的三个好处，每条用一句话说明。'}], 160)
print('BASIC', json.dumps(RESULTS['basic'], ensure_ascii=False), flush=True)
first = {'role':'user','content':'我给这个盒子起名为青竹。请只回复：记住了。'}
reply = chat([first], 24)['choices'][0]['message']
RESULTS['memory'] = chat([first,reply,{'role':'user','content':'我给这个盒子起的名字是什么？只回答名字。'}],24)
assert '青竹' in RESULTS['memory']['choices'][0]['message']['content'], RESULTS['memory']
print('HISTORY', json.dumps(RESULTS['memory'], ensure_ascii=False), flush=True)
streamed = []
last = None
with post({'model':'qwen3.5-2b','messages':[{'role':'user','content':'请只回复：你好，模型已准备就绪。'}],'max_tokens':32,'temperature':0.0,'stream':True}) as response:
    for line in response:
        decoded = line.decode('utf-8').strip()
        if not decoded.startswith('data: '): continue
        data = decoded[6:]
        if data == '[DONE]': break
        item = json.loads(data)
        assert 'error' not in item, item
        streamed.append(item['choices'][0]['delta'].get('content',''))
        if 'metrics' in item: last = item
RESULTS['stream'] = {'text': ''.join(streamed), 'final': last}
assert RESULTS['stream']['text'].strip() and last is not None
print('STREAM', json.dumps(RESULTS['stream'],ensure_ascii=False), flush=True)
try:
    post({'messages':[{'role':'user','content':'hi'}],'max_tokens':0})
except urllib.error.HTTPError as error:
    assert error.code == 400
    RESULTS['invalid_request_status'] = error.code
else:
    raise AssertionError('Expected 400 for invalid token limit')
Path(__file__).with_name('smoke-test-results.json').write_text(json.dumps(RESULTS,ensure_ascii=False,indent=2),encoding='utf-8')
print('ALL_SMOKE_TESTS_PASSED', flush=True)
