import hashlib
import json
import math
import re

ID=re.compile(r'^[a-f0-9]{32}$')

class MeetingError(Exception):
    def __init__(self,status,message):super().__init__(message);self.status=status

def strict_json(raw):
    def pairs(items):
        value={}
        for key,item in items:
            if key in value:raise MeetingError(400,'JSON字段重复')
            value[key]=item
        return value
    try:return json.loads(raw,object_pairs_hook=pairs,parse_constant=lambda _:(_ for _ in ()).throw(ValueError('non-finite')))
    except (ValueError,TypeError,UnicodeDecodeError):raise MeetingError(400,'JSON格式有误') from None

def canonical(value):return json.dumps(value,ensure_ascii=False,separators=(',',':'))
def fingerprint(value):return hashlib.sha256(canonical(value).encode()).hexdigest()
def identifier(value):
    if not isinstance(value,str) or not ID.fullmatch(value):raise MeetingError(400,'标识格式有误')
    return value
def integer(value,minimum=0,maximum=2**53-1):
    if type(value) is not int or not minimum<=value<=maximum:raise MeetingError(400,'数字范围有误')
    return value
def text(value,maximum=20000):
    if not isinstance(value,str) or len(value)>maximum:raise MeetingError(400,'文字格式或长度有误')
    return value
def segment(value):
    if not isinstance(value,dict):raise MeetingError(400,'转写段格式有误')
    start=integer(value.get('startSample'));end=integer(value.get('endSample'))
    if end<=start:raise MeetingError(400,'转写时间范围有误')
    return dict(id=identifier(value.get('id')),startSample=start,endSample=end,
                rawText=text(value.get('rawText')),text=text(value.get('text')))

def snapshot(segments):
    ordered=sorted(segments,key=lambda s:(s['startSample'],s['id']))
    return {'segments':ordered}
