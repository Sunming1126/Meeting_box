"""ADB UI helper restricted to this project's emulator; never touches other devices."""
import argparse
import re
import subprocess
import time
import xml.etree.ElementTree as ET
from pathlib import Path

ADB=['adb','-s','emulator-5556']
ROOT=Path(__file__).resolve().parents[1]/'tests/huiyi/emulator'

def run(*args,**kw):return subprocess.run(ADB+list(args),check=True,**kw)
def nodes():
    for _ in range(5):
        run('shell','rm','-f','/sdcard/huiyi-window.xml',stdout=subprocess.DEVNULL)
        run('shell','uiautomator','dump','/sdcard/huiyi-window.xml',stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        result=subprocess.run(ADB+['exec-out','cat','/sdcard/huiyi-window.xml'],stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
        if result.returncode==0 and result.stdout.strip():
            data=result.stdout
            (ROOT/'window.xml').write_bytes(data)
            return list(ET.fromstring(data).iter('node'))
        time.sleep(.5)
    raise RuntimeError('No fresh UI hierarchy available')
def click(rid=None,text=None):
    found=[n for n in nodes() if (rid and n.attrib.get('resource-id','').endswith(rid)) or (text is not None and n.attrib.get('text')==text)]
    assert found,('UI element not found',rid,text)
    n=found[0];nums=list(map(int,re.findall(r'\d+',n.attrib['bounds'])))
    run('shell','input','tap',str((nums[0]+nums[2])//2),str((nums[1]+nums[3])//2))
def screenshot(name):
    assert re.fullmatch('[a-zA-Z0-9_-]+',name)
    path=ROOT/(name+'.png');path.write_bytes(subprocess.check_output(ADB+['exec-out','screencap','-p']));print(path)
def show():
    for n in nodes():
        if n.attrib.get('text') or n.attrib.get('content-desc'):
            print(n.attrib.get('text',''),n.attrib.get('content-desc',''),n.attrib.get('resource-id',''),n.attrib.get('bounds',''))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('action',choices=['show','click-id','click-text','screen','back']);p.add_argument('value',nargs='?');a=p.parse_args()
    if a.action=='show':show()
    elif a.action=='click-id':click(rid=a.value)
    elif a.action=='click-text':click(text=a.value)
    elif a.action=='screen':screenshot(a.value)
    elif a.action=='back':run('shell','input','keyevent','4')
