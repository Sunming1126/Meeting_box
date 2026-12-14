import subprocess
from prepare_mobile_docker_qa_20261206 import ROOT,target
adb=['adb','-s','1f25a7cf58fbe098']
def run(*args):subprocess.run(adb+list(args),check=True)
run('push',str(target),'/tmp/mobile-docker-qa.tar')
run('push',str(ROOT/'tools/docker_gateway_qa_20261206.py'),'/home/sinz/mobile-offline-qa-20261206/docker-gateway.py')
run('shell','mkdir -p /home/sinz/mobile-offline-qa-20261206/docker-context /home/sinz/meeting-app/models/mobile')
run('push',str(ROOT/'downloads/research/huiyi-20261205/models/silero_vad.onnx'),'/home/sinz/meeting-app/models/mobile/silero_vad.onnx')
run('shell','tar -xf /tmp/mobile-docker-qa.tar -C /home/sinz/mobile-offline-qa-20261206/docker-context && docker build --network=none -t rk3588-meeting:mobile-offline-qa /home/sinz/mobile-offline-qa-20261206/docker-context')
run('shell','docker run -d --name rk3588-mobile-gateway-qa --network host --security-opt no-new-privileges:true -e MEETING_MOBILE_DATA=/qa-data -e PYTHONPATH=/app -v /home/sinz/mobile-offline-qa-20261206/data:/qa-data -v /home/sinz/meeting-app/models:/app/meeting/models:ro -v /home/sinz/mobile-offline-qa-20261206/docker-gateway.py:/tmp/docker-gateway.py:ro --entrypoint /opt/venv/bin/python rk3588-meeting:mobile-offline-qa /tmp/docker-gateway.py')
run('forward','tcp:18196','tcp:8197')
