import sys,os,hashlib,base64
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parent/'ssh-deps'))
import paramiko
class PinnedKey(paramiko.MissingHostKeyPolicy):
 def missing_host_key(self,client,hostname,key):
  fp=base64.b64encode(hashlib.sha256(key.asbytes()).digest()).decode().rstrip('=')
  if fp!='Mj9bgeLrkGuv4674ft5J9h4+OySJp/UON4C0HUFuYJs':raise RuntimeError('Server host key changed')
c=paramiko.SSHClient();c.set_missing_host_key_policy(PinnedKey())
c.connect('47.104.9.105',username='root',password=sys.stdin.readline().strip(),timeout=15,auth_timeout=15,look_for_keys=False,allow_agent=False)
try:
 if sys.argv[1]=='run':
  script=Path(sys.argv[2]);sftp=c.open_sftp();dest='/tmp/rk3588-'+script.name;f=sftp.file(dest,'w');f.write(script.read_text(encoding='utf-8-sig').replace('\r\n','\n'));f.close();sftp.close();cmd='bash '+dest
 elif sys.argv[1]=='get':
  sftp=c.open_sftp();sftp.get(sys.argv[2],sys.argv[3]);sftp.close();print('DOWNLOADED');sys.exit(0)
 elif sys.argv[1]=='put':
  sftp=c.open_sftp();sftp.put(sys.argv[2],sys.argv[3]);sftp.close();print('UPLOADED');sys.exit(0)
 else:cmd=sys.argv[2]
 _,out,err=c.exec_command(cmd,timeout=600)
 for line in out:print(line,end='',flush=True)
 print(err.read().decode(),file=sys.stderr);sys.exit(out.channel.recv_exit_status())
finally:c.close()
