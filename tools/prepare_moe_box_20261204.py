"""Restore valid 2B defaults without starting the user-stopped container."""
from pathlib import Path
import subprocess

backup = Path('/home/sinz/qwen35-4b-test-20261202')
server = backup/'server-2b.py'
gateway = backup/'gateway-2b.py'
assert "MODEL_NAME = 'qwen3.5-2b'" in server.read_text()
assert "['qwen3.5-2b','sensevoice-small']" in gateway.read_text()
assert Path('/home/sinz/rkllm-qwen35/models/qwen3.5-2b_w8a8_rk3588.rkllm').is_file()
assert subprocess.check_output(['docker','inspect','-f','{{.State.Running}}','rk3588-meeting'],text=True).strip()=='false'
for source, dest in ((server,'/app/llm/server.py'), (gateway,'/app/gateway.py')):
    subprocess.run(['docker','cp',str(source),'rk3588-meeting:'+dest],check=True)
assert subprocess.check_output(['docker','inspect','-f','{{.State.Running}}','rk3588-meeting'],text=True).strip()=='false'
print('2B defaults restored offline; container remains stopped',flush=True)
