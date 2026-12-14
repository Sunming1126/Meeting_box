"""Read GGUF context metadata without loading weights or extra dependencies."""
import json
from pathlib import Path
import struct
import sys

FORMATS = {0:'B',1:'b',2:'H',3:'h',4:'I',5:'i',6:'f',7:'?',10:'Q',11:'q',12:'d'}
with Path(sys.argv[1]).open('rb') as f:
    def number(fmt):
        return struct.unpack('<'+fmt,f.read(struct.calcsize('<'+fmt)))[0]
    def string():
        return f.read(number('Q')).decode('utf-8')
    def value(kind, keep=True):
        if kind == 8:
            length = number('Q')
            if keep:
                return f.read(length).decode('utf-8')
            f.seek(length,1)
        elif kind == 9:
            subtype,count = number('I'),number('Q')
            if subtype in FORMATS:
                f.seek(count*struct.calcsize('<'+FORMATS[subtype]),1)
            else:
                for _ in range(count):
                    value(subtype,False)
        else:
            return number(FORMATS[kind])
    assert f.read(4) == b'GGUF'
    version,tensors,fields = number('I'),number('Q'),number('Q')
    output = {'gguf_version':version,'tensors':tensors}
    for _ in range(fields):
        key,kind = string(),number('I')
        keep = key in ('general.architecture','general.name','general.file_type') or key.endswith(('.context_length','.expert_count','.expert_used_count'))
        result = value(kind,keep)
        if keep:
            output[key] = result
    print(json.dumps(output,ensure_ascii=False,indent=2))
