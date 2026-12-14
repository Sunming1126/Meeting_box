"""Enable the meeting box's dedicated offline hotspot using USB management."""
import json
import secrets
import subprocess
from pathlib import Path

root = Path(__file__).resolve().parents[1]
adb = str(Path.home() / 'AppData/Local/Android/Sdk/platform-tools/adb.exe')
profile = 'RK3588-Meeting'
secret = root / '.secrets/meeting-hotspot.json'
if not secret.exists():
    secret.write_text(json.dumps({'ssid': 'BoxMeeting-3588', 'password': secrets.token_urlsafe(12),
                                 'address': 'http://192.168.50.1:8091'}, indent=2))
settings = json.loads(secret.read_text())


def run(command):
    result = subprocess.run([adb, '-s', '1f25a7cf58fbe098', 'shell', command],
                            capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=55)
    if result.returncode:
        # Avoid echoing commands containing passwords.
        raise RuntimeError('Hotspot setup failed: ' + result.stderr.strip())
    return result.stdout


existing = run('nmcli -t -f NAME connection show').splitlines()
if profile not in existing:
    run(f'nmcli connection add type wifi ifname wlan0 con-name {profile} ssid {settings["ssid"]}')
run(f'nmcli connection modify {profile} 802-11-wireless.mode ap 802-11-wireless.band bg '
    '802-11-wireless.channel 1 802-11-wireless.powersave 2 '
    '802-11-wireless-security.proto rsn 802-11-wireless-security.pairwise ccmp '
    '802-11-wireless-security.group ccmp 802-11-wireless-security.pmf 1 '
    'ipv4.method shared ipv4.addresses 192.168.50.1/24 ipv6.method disabled '
    f'wifi-sec.key-mgmt wpa-psk wifi-sec.psk {settings["password"]} connection.autoconnect yes connection.autoconnect-priority 100')
print(run(f'nmcli --wait 35 connection up {profile}'))
print(run('PAGER=cat nmcli -f GENERAL.STATE,IP4.ADDRESS device show wlan0'))
print('Hotspot credentials saved privately in .secrets/meeting-hotspot.json')
