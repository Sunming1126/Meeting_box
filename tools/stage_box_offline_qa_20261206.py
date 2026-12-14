import subprocess
import tarfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'tests/mobile_offline/20261206';OUT.mkdir(parents=True,exist_ok=True)
target=OUT/'box-qa-source.tar'
with tarfile.open(target,'w') as archive:
    source=ROOT/'apps/meeting'
    for name in ['mobile_gateway.py','group_meetings.py','group_audio.py']:
        archive.add(source/name,arcname=name)
    for file in (source/'meeting_v2').rglob('*.py'):archive.add(file,arcname=str(file.relative_to(source)))
    for name in ['box_offline_qa_host_20261206.py','huiyi_box_model_host_20261205.py']:archive.add(ROOT/'tools'/name,arcname=name)
adb=['adb','-s','1f25a7cf58fbe098']
subprocess.run(adb+['push',str(target),'/tmp/mobile-offline-qa-source.tar'],check=True)
subprocess.run(adb+['shell','mkdir -p /home/sinz/mobile-offline-qa-20261206 && tar -xf /tmp/mobile-offline-qa-source.tar -C /home/sinz/mobile-offline-qa-20261206'],check=True)
subprocess.run(adb+['forward','tcp:18196','tcp:8196'],check=True)
print('Staged source only; QA loopback forwarded to 18196. No production changes.')
