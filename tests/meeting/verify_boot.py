import json,time,subprocess,requests
from pathlib import Path
from openai import OpenAI
ROOT=Path(__file__).resolve().parents[2]
cred=json.loads((ROOT/'.secrets/public-access.json').read_text())
base=cred['url'].rstrip('/')
start=time.time();ready=False
for attempt in range(90):
 try:
  r=requests.get(base+'/health',auth=(cred['username'],cred['password']),timeout=5)
  if r.status_code==200:ready=True;break
 except requests.RequestException:pass
 time.sleep(4)
assert ready,'Web did not recover after reboot'
result={'web_recovery_seconds':time.time()-start,'web_health':r.json()}
cmd=['ssh','-F',str(ROOT/'deployments/public/ssh_config'),'rk3588-box','cat /proc/sys/kernel/random/boot_id; systemctl is-active docker rk3588-public-tunnel rk3588-public-sshd rk3588-x11vnc rk3588-novnc; curl -s -o /dev/null -w "%{http_code}" http://127.0.0.1:6080/vnc.html']
r=subprocess.run(cmd,capture_output=True,text=True,timeout=30)
assert r.returncode==0,r.stderr
result['ssh_services_desktop']=r.stdout
c=OpenAI(base_url=base+'/v1',api_key=(ROOT/'.secrets/api_key').read_text().strip(),timeout=120,max_retries=2)
out=c.chat.completions.create(model='qwen3.5-2b',messages=[{'role':'user','content':'只回答：启动成功'}],max_tokens=30)
assert out.choices[0].message.content
result['llm']=out.choices[0].message.content
r=requests.get(base+'/api/meetings',auth=(cred['username'],cred['password']),timeout=20);r.raise_for_status()
result['preserved_meetings']=len(r.json());assert result['preserved_meetings']>=7
(ROOT/'tests/meeting/boot-verification.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
print('BOOT_VERIFICATION_PASSED',result['preserved_meetings'],round(result['web_recovery_seconds'],1))
