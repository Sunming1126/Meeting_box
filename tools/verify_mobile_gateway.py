"""Read-only checks for the user-authorized unauthenticated LAN prototype."""
import json
import urllib.error
import urllib.request
from pathlib import Path

root = Path(__file__).resolve().parents[1]
results = {}


def check(name, path, expected, auth=None, origin=None):
    headers = {} if auth is None else {'Authorization': 'Bearer ' + auth}
    if origin:
        headers['Origin'] = origin
    req = urllib.request.Request('http://127.0.0.1:8091' + path, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=10) as response:
            status = response.status
    except urllib.error.HTTPError as error:
        status = error.code
    assert status == expected, (name, status)
    results[name] = status


check('no_credentials_health', '/health', 200)
check('legacy_auth_header_not_required', '/health', 200, auth='invalid')
check('history_readable', '/api/meetings', 200)
check('internal_asr_not_exposed', '/internal/transcribe', 404)
check('web_origin_rejected', '/health', 403, origin='http://example.invalid')
(root / 'tests/mobile/gateway-verification.json').write_text(json.dumps({'passed': True, 'app_auth_required': False, 'checks': results}, indent=2))
print('PASS: no-auth LAN gateway contract checks')
