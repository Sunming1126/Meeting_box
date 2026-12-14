import os
import re
from pathlib import Path
from ..domain.contracts import MeetingError

FILES={
 'sensevoice':('model.int8.onnx',239233841,'c71f0ce00bec95b07744e116345e33d8cbbe08cef896382cf907bf4b51a2cd51'),
 'tokens':('tokens.txt',315894,'f449eb28dc567533d7fa59be34e2abca8784f771850c78a47fb731a31429a1dc'),
 'vad':('silero_vad.onnx',1807522,'a35ebf52fd3ce5f1469b2a36158dba761bc47b973ea3382b3186ca15b1f5af28')}

class ModelDistribution:
    def __init__(self,root=None):self.root=Path(root or os.environ.get('MEETING_PHONE_MODEL_DIR','/app/meeting/models'))
    def path(self,key):
        if key not in FILES:raise MeetingError(404,'未找到模型文件')
        name,size,_=FILES[key]
        candidates=[self.root/'mobile'/name,self.root/name]
        if key!='vad':candidates.extend([self.root/'sherpa-onnx-sense-voice-zh-en-ja-ko-yue-int8-2024-07-17'/name,self.root/'sense-voice'/name])
        for path in candidates:
            if path.is_file() and path.stat().st_size==size:return path
        raise MeetingError(503,'盒子尚未准备匹配的手机识别模型')
    def manifest(self):
        return dict(version='sensevoice-20240717-int8',files=[dict(id=k,name=v[0],bytes=v[1],sha256=v[2],path='/api/models/mobile-asr/files/'+k) for k,v in FILES.items()])
    def send_file(self,handler,key):
        path=self.path(key);size=path.stat().st_size;start=0;end=size-1;status=200
        requested=handler.headers.get('Range')
        if requested:
            match=re.fullmatch(r'bytes=(\d+)-(\d*)',requested)
            if match is None:raise MeetingError(416,'下载范围有误')
            start=int(match[1]);end=min(size-1,int(match[2]) if match[2] else size-1)
            if not 0<=start<=end<size:raise MeetingError(416,'下载范围超出文件')
            status=206
        handler.send_response(status);handler.send_header('Content-Type','application/octet-stream')
        handler.send_header('Content-Length',str(end-start+1));handler.send_header('Accept-Ranges','bytes')
        if status==206:handler.send_header('Content-Range',f'bytes {start}-{end}/{size}')
        handler.end_headers()
        with path.open('rb') as file:
            file.seek(start);remaining=end-start+1
            while remaining:
                chunk=file.read(min(65536,remaining))
                if not chunk:break
                handler.wfile.write(chunk);remaining-=len(chunk)
