"""Run on the box: delete only three user-approved, previously inventoried archives."""
import json
import shutil
import subprocess
from pathlib import Path

root = Path('/home/sinz/meeting-docker').resolve()
targets = {
    root / 'release/rk3588-meeting-models.tar': 3220664320,
    root / 'release/rk3588-meeting-image.tar.gz': 496096786,
    root / 'portable-export-20261127/rk3588-meeting-image.tar.gz': 496116121,
}
mounts = json.loads(subprocess.check_output(['docker', 'inspect', 'rk3588-meeting']))[0]['Mounts']
active = [Path(m['Source']).resolve() for m in mounts]
before = shutil.disk_usage('/').free
for path, size in targets.items():
    assert not path.is_symlink() and path.is_file(), str(path)
    resolved = path.resolve()
    assert resolved.is_relative_to(root) and resolved != root
    assert not any(resolved == m or resolved.is_relative_to(m) for m in active), 'Active mount target'
    assert path.stat().st_size == size, 'Archive changed since inventory: ' + str(path)
deleted = []
for path, size in targets.items():
    path.unlink()
    assert not path.exists()
    deleted.append({'path': str(path), 'bytes': size})
subprocess.run(['sync'], check=True)
print(json.dumps({'deleted': deleted, 'logical_bytes': sum(targets.values()),
                  'free_before': before, 'free_after': shutil.disk_usage('/').free}, indent=2), flush=True)
