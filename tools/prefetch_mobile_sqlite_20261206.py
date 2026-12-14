"""Populate the project-local native-hook cache with SHA256-pinned upstream assets."""
import concurrent.futures
import hashlib
import json
import re
import urllib.parse
import urllib.request
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
APP=ROOT/'apps/meeting_mobile'
config=json.loads((APP/'.dart_tool/package_config.json').read_text(encoding='utf-8'))
uri=next(p['rootUri'] for p in config['packages'] if p['name']=='sqlite3')
package=Path(urllib.request.url2pathname(urllib.parse.urlparse(uri).path))
hashes=(package/'lib/src/hook/asset_hashes.dart').read_text(encoding='utf-8')
tag=re.search(r"releaseTag = '([^']+)'",hashes).group(1)
assets=['sqlite3.x64.windows.dll','libsqlite3.x64.android.so','libsqlite3.arm64.android.so','libsqlite3.arm.android.so']

def fetch(name):
    digest=re.search(re.escape("'"+name+"': '")+r"([a-f0-9]{64})'",hashes).group(1)
    url=f'https://github.com/simolus3/sqlite3.dart/releases/download/{tag}/{name}'
    directory=APP/'.dart_tool/hooks_runner/shared/sqlite3/build'/('download-'+digest[:8])
    directory.mkdir(parents=True,exist_ok=True)
    target=directory/('sqlite3.dll' if name.endswith('.dll') else 'libsqlite3.so')
    if not target.exists() or hashlib.sha256(target.read_bytes()).hexdigest()!=digest:
        with urllib.request.urlopen(url,timeout=60) as response:data=response.read()
        assert hashlib.sha256(data).hexdigest()==digest,name
        temporary=target.with_suffix('.download');temporary.write_bytes(data);temporary.replace(target)
    result={'asset':name,'url':url,'bytes':target.stat().st_size,'sha256':digest}
    print(json.dumps(result),flush=True);return result

if __name__=='__main__':
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:results=list(pool.map(fetch,assets))
    destination=ROOT/'tests/mobile_offline/20261206';destination.mkdir(parents=True,exist_ok=True)
    (destination/'sqlite-provenance.json').write_text(json.dumps(results,indent=2),encoding='utf-8')
