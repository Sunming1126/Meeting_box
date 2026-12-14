"""Copy canonical meeting source into both Docker contexts; never copy data, keys, or weights."""
import hashlib
import shutil
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
SOURCE=ROOT/'apps/meeting'
TARGETS=[ROOT/'docker/context/app',ROOT/'docker/portable/build-context/app']

def build():
    copied=[]
    for target in TARGETS:
        llm=target/'llm/server.py';llm.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(ROOT/'deployments/qwen35/server.py',llm);copied.append(llm)
        for name in ['mobile_gateway.py','group_meetings.py','group_audio.py']:
            destination=target/name;destination.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(SOURCE/name,destination);copied.append(destination)
        destination=target/'meeting/server.py';destination.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(SOURCE/'server.py',destination);copied.append(destination)
        for source in (SOURCE/'meeting_v2').rglob('*'):
            if not source.is_file() or source.suffix not in {'.py','.md','.json'}:continue
            destination=target/'meeting_v2'/source.relative_to(SOURCE/'meeting_v2')
            destination.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(source,destination);copied.append(destination)
    for destination in copied:
        assert destination.resolve().is_relative_to(ROOT/'docker')
    print(f'Synchronized {len(copied)} source and contract files across two Docker contexts.')
    return copied

if __name__=='__main__':build()
