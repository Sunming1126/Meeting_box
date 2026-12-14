import re
from urllib.parse import urlsplit
from ..domain.contracts import MeetingError,strict_json

MEETING=re.compile(r'/api/v2/meetings/([a-f0-9]{32})(?:/(transcript-batches|seal|summaries|snapshots|annotations)(?:/([a-f0-9]{32}))?)?')

def public_route(service,handler):
    if handler.command!='GET':return False
    path=urlsplit(handler.path).path
    if path=='/api/capabilities':handler.reply(200,service.capabilities());return True
    if path=='/api/models/mobile-asr/manifest':handler.reply(200,service.models.manifest());return True
    match=re.fullmatch(r'/api/models/mobile-asr/files/([a-z]+)',path)
    if match:service.models.send_file(handler,match[1]);return True
    return False

def private_route(service,handler,account,raw):
    path=urlsplit(handler.path).path;post=handler.command=='POST'
    if path=='/api/v2/meetings' and not post:
        handler.reply(200,service.store.list_meetings(account));return True
    if path=='/api/v2/meetings/import' and post:
        payload=strict_json(raw)
        if not isinstance(payload,dict):raise MeetingError(400,'请求应为JSON对象')
        handler.reply(200,service.store.create(account,payload));return True
    match=MEETING.fullmatch(path)
    if not match:return False
    mid,action,ident=match.groups()
    if not post:
        if action is None:result=service.store.get_meeting(account,mid)
        elif action=='snapshots' and ident:result=service.store.get_snapshot(account,mid,ident)
        elif action=='summaries' and ident:result=service.store.get_summary(account,mid,ident)
        else:raise MeetingError(404,'未找到接口')
    else:
        payload=strict_json(raw)
        if not isinstance(payload,dict):raise MeetingError(400,'请求应为JSON对象')
        if action=='transcript-batches' and not ident:result=service.store.batch(account,mid,payload)
        elif action=='seal' and not ident:result=service.store.seal(account,mid,payload)
        elif action=='summaries' and not ident:
            result=service.store.enqueue_summary(account,mid,payload)
            if service.worker:service.worker.wake.set()
        elif action=='annotations' and not ident:result=service.store.annotations(account,mid,payload)
        else:raise MeetingError(404,'未找到接口')
    handler.reply(200,result);return True
