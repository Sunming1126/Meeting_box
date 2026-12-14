"""Pregrant microphone on a newly installed emulator test app, never on phones."""
import subprocess
import os
import time
from pathlib import Path
adb = str(Path.home() / 'AppData/Local/Android/Sdk/platform-tools/adb.exe')
deadline = time.monotonic() + 120
while time.monotonic() < deadline:
    result = subprocess.run([adb, '-s', os.environ.get('MEETING_TEST_DEVICE', 'emulator-5556'), 'shell', 'pm', 'grant',
                             'cn.localmeeting.meeting_mobile', 'android.permission.RECORD_AUDIO'], capture_output=True)
    if result.returncode == 0:
        print('Emulator microphone permission granted', flush=True)
        break
    time.sleep(.2)
else:
    raise RuntimeError('Emulator test application was not installed in time')
