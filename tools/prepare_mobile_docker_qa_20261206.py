import tarfile
from pathlib import Path
from build_meeting_context import build,ROOT
build()
source=ROOT/'docker/context';target=ROOT/'tests/mobile_offline/20261206/docker-context-qa.tar'
with tarfile.open(target,'w') as archive:
    archive.add(source/'Dockerfile.update',arcname='Dockerfile')
    for name in ['mobile_gateway.py','group_meetings.py','group_audio.py','supervisor.py','meeting/server.py','llm/server.py']:
        archive.add(source/'app'/name,arcname='app/'+name)
    for directory in ['meeting_v2','meeting/web']:
        for file in (source/'app'/directory).rglob('*'):
            if file.is_file() and '__pycache__' not in file.parts:archive.add(file,arcname=str(file.relative_to(source)))
print(target)
