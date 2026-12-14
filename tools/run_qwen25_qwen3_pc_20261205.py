"""Wait for verified downloads, USB upload, isolated model tests, collect evidence."""
import hashlib,json,subprocess,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
D=ROOT/'downloads/qwen25-qwen3-20261205'
E=ROOT/'tests/models/qwen25-qwen3-20261205'
BOX='/home/sinz/qwen25-qwen3-test-20261205'
SERIAL='1f25a7cf58fbe098'
def run(*args,**kwargs):
 print('RUN',*map(str,args),flush=True)
 return subprocess.run(list(map(str,args)),check=True,cwd=ROOT,**kwargs)
for model in json.loads((D/'manifest.json').read_text(encoding='utf-8')):
 path=D/model['filename']
 while not path.exists() or path.stat().st_size!=model['size']:
  time.sleep(3)
 with path.open('rb') as f:
  assert hashlib.file_digest(f,'sha256').hexdigest()==model['sha256']
 print('DOWNLOAD SHA VERIFIED',model['id'],flush=True)
 run('pwsh','-NoProfile','-File',ROOT/'tools/transfer_qwen25_qwen3_20261205.ps1','-Action','upload','-ModelId',model['id'],'-Manifest',D/'manifest.json','-Concurrency','12')
 with (E/(model['id']+'-runner.log')).open('w',encoding='utf-8') as log:
  run('adb','-s',SERIAL,'shell','python3',BOX+'/test_models.py','--only',model['id'],stdout=log,stderr=subprocess.STDOUT)
 run('adb','-s',SERIAL,'pull',BOX+'/'+model['id'],E)
 run('adb','-s',SERIAL,'pull',BOX+'/status-result.json',E/('status-'+model['id']+'.json'))
 print('TEST COLLECTED',model['id'],flush=True)
run('adb','-s',SERIAL,'shell',"df -h /; free -m; docker ps -a --format '{{.Names}} {{.Status}}'; test ! -e /home/sinz/qwen15-moe-test-20261204/models/Qwen1.5-MoE-A2.7B-Chat-IQ3_XXS.gguf")
print('ALL TESTS COLLECTED; production remains stopped',flush=True)
