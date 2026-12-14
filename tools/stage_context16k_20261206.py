"""Build a source-only incremental image; retain existing weights and private volumes."""
import subprocess
import tarfile
from pathlib import Path
from build_meeting_context import build,ROOT
build()
out=ROOT/'tests/models/context16k-deployment-20261206';out.mkdir(parents=True,exist_ok=True)
source=ROOT/'docker/context';target=out/'build-context.tar'
with tarfile.open(target,'w') as archive:
    archive.add(source/'Dockerfile.update',arcname='Dockerfile')
    for name in ['llm/server.py','mobile_gateway.py','group_meetings.py','group_audio.py','supervisor.py','meeting/server.py']:
        archive.add(source/'app'/name,arcname='app/'+name)
    for directory in ['meeting_v2','meeting/web']:
        for file in (source/'app'/directory).rglob('*'):
            if file.is_file() and '__pycache__' not in file.parts:archive.add(file,arcname=str(file.relative_to(source)))
adb=['adb','-s','1f25a7cf58fbe098']
for args in [['push',str(target),'/tmp/context16k-build.tar'],['shell','mkdir -p /home/sinz/context16k-deploy-20261206/build-context'],['shell','tar -xf /tmp/context16k-build.tar -C /home/sinz/context16k-deploy-20261206/build-context && docker build --network=none -t rk3588-meeting:1.4-16k /home/sinz/context16k-deploy-20261206/build-context']]:
    subprocess.run(adb+args,check=True)
