"""Run as image entrypoint without mounted models, credentials or user data."""
import json
from pathlib import Path

assert not list(Path('/app/meeting/data').glob('*.json')), 'Image contains meeting data'
assert not Path('/run/secrets/api_key').exists(), 'Image contains a preconfigured API key'
assert not list(Path('/root/.ssh').glob('*')), 'Image contains SSH identity material'
assert not list(Path('/app').rglob('*.jks')), 'Image contains signing private keys'
assert not list(Path('/app').rglob('.secrets')), 'Image contains a private project directory'
for relative in ['mobile_gateway.py', 'meeting/server.py', 'supervisor.py']:
    assert (Path('/app') / relative).exists()
assert '/app/mobile_gateway.py' in Path('/app/supervisor.py').read_text()
print(json.dumps({'passed': True, 'no_user_meetings': True, 'no_preconfigured_api_key': True,
                  'no_ssh_identity_or_android_signing_key': True, 'mobile_gateway_in_supervisor': True}))
