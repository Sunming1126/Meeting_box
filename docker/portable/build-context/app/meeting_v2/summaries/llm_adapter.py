import json
import urllib.error
import urllib.request
from ..domain.contracts import MeetingError,strict_json

class ModelBusy(Exception):pass

class ModelOutputError(MeetingError):
    def __init__(self, reason, message):
        super().__init__(422,message)
        self.reason=reason

class LocalModelAdapter:
    def __init__(self,base='http://127.0.0.1:8080'):self.base=base
    def configuration(self):
        with urllib.request.urlopen(self.base+'/health',timeout=5) as response:health=json.load(response)
        return health.get('model','qwen3.5-2b'),min(int(health.get('context',2048)),16384)
    def __call__(self,system,user,limit=600):
        model,context=self.configuration()
        # UTF-8 bytes upper-bound text tokens conservatively; reserve native chat wrappers.
        if len((system+user).encode())+limit+128>context:raise ModelOutputError('context','总结输入超出当前运行窗口，请分段处理')
        payload={'model':model,'messages':[{'role':'system','content':system},{'role':'user','content':user}],
                 'temperature':.1,'max_tokens':limit,'enable_thinking':False}
        request=urllib.request.Request(self.base+'/v1/chat/completions',json.dumps(payload).encode(),{'Content-Type':'application/json'})
        try:
            with urllib.request.urlopen(request,timeout=900) as response:result=json.load(response)
        except urllib.error.HTTPError as error:
            if error.code in (409,429,503):raise ModelBusy() from None
            raise MeetingError(503,'本地大模型请求失败') from None
        choice=result['choices'][0]
        if choice.get('finish_reason')=='length' or result.get('usage',{}).get('completion_tokens',0)>=limit-1:
            raise ModelOutputError('truncated','模型输出被截断，已保留原文和旧总结，请重试')
        raw=choice['message'].get('content','').strip()
        if '</think>' in raw:raw=raw.split('</think>',1)[1].strip()
        start,end=raw.find('{'),raw.rfind('}')
        if start<0 or end<start:raise ModelOutputError('format','模型未返回结构化纪要，原文已保留')
        try:return strict_json(raw[start:end+1])
        except MeetingError as error:raise ModelOutputError('format','模型返回的纪要 JSON 无效') from error
