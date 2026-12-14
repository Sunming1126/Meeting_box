import socket,json,urllib.request,hashlib,struct,secrets,subprocess
subprocess.run(['sudo','-n','nmcli','connection','modify','sinzbot','connection.autoconnect-priority','200'],check=True)
address='192.168.1.57';base='http://'+address
with urllib.request.urlopen(base+':8093/release.json') as response:release=json.load(response)
assert release['pageUrl']==base+':8093/'
with urllib.request.urlopen(base+':8093/') as response:
 html=response.read().decode();assert 'sinzbot Wi-Fi' in html and '192.168.50.1' not in html
with urllib.request.urlopen(urllib.request.Request(base+':8093/app.apk',headers={'Range':'bytes=0-1023'})) as response:
 assert response.status==206 and response.read().startswith(b'PK');apk_range=True
nonce=secrets.token_bytes(16)
with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as s:
 s.settimeout(5);s.sendto(b'RKBOX?1:'+nonce+struct.pack('!H',0),(address,8092));packet,peer=s.recvfrom(64)
 assert packet[:8]==b'RKBOX!1:' and packet[8:24]==nonce
 port=struct.unpack('!H',packet[24:26])[0];assert port==8091
result={'wifi':'sinzbot','address':address,'download':release['pageUrl'],'meeting':'http://'+address+':8091','discoveryPort':port,'discoveryPeer':peer[0],'apkRange':apk_range,'installerRelease':release,'autoconnectPriority':200,'scope':'on-box LAN-address HTTP and discovery; physical phone not operated'}
from pathlib import Path
Path('/home/sinz/sinzbot-lan-20261214.json').write_text(json.dumps(result,ensure_ascii=False,indent=2));print(json.dumps(result))
