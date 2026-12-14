"""Stop only this reproduction's helpers and record final box state."""
import json
import socket
import subprocess
from pathlib import Path

E=Path(__file__).resolve().parents[1]/'tests/huiyi'
ADB=['adb','-s','1f25a7cf58fbe098']
def out(*a):return subprocess.check_output(ADB+list(a),text=True).strip()
def hosts():
    p=subprocess.run(ADB+['shell','pgrep','-af','/home/sinz/huiyi-repro-20261205/[m]odel-host.py'],capture_output=True,text=True)
    return [x for x in p.stdout.splitlines() if x.strip()]
def main():
    for line in hosts():
        pid,command=line.strip().split(None,1)
        assert pid.isdigit() and 'python' in command and '/home/sinz/huiyi-repro-20261205/model-host.py' in command
        subprocess.run(ADB+['shell','kill',pid],check=True)
    for port in [18180,18194]:
        subprocess.run(ADB+['forward','--remove','tcp:'+str(port)],check=True)
    running=out('shell','docker','ps','--format','{{.Names}}')
    production=out('shell','docker','inspect','-f','{{.State.Status}}','rk3588-meeting')
    listeners={}
    for port in [18180,18181,18194]:
        with socket.socket() as s:
            s.settimeout(1);listeners[str(port)]=s.connect_ex(('127.0.0.1',port))==0
    result={'running_containers':running,'production_status':production,'test_host_processes':hosts(),
            'own_pc_ports_listening':listeners,'df':out('shell','df','-h','/'),'memory':out('shell','free','-m')}
    (E/'final-state.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(result,ensure_ascii=False,indent=2))
    assert not running and production=='exited' and not result['test_host_processes'] and not any(listeners.values())

if __name__=='__main__':main()
