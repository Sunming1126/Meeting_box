set -eu
cp -an /etc/nginx/sites-available/rk3588-meeting /etc/nginx/sites-available/rk3588-meeting.pre-api
python3 - <<'PY'
from pathlib import Path
p=Path('/etc/nginx/sites-available/rk3588-meeting');s=p.read_text()
if 'location /v1/' not in s:
 s=s.replace(' location / {\n  proxy_pass', ' location /internal/ { return 404; }\n location /v1/ {\n  auth_basic off;\n  client_max_body_size 25m;\n  proxy_pass http://127.0.0.1:18091;\n  proxy_set_header Authorization $http_authorization;\n  proxy_buffering off;\n  proxy_read_timeout 360s;\n  proxy_send_timeout 360s;\n }\n location / {\n  proxy_pass')
 p.write_text(s)
p=Path('/etc/ssh/sshd_config.d/70-rk3588-meeting.conf');s=p.read_text().replace('PermitListen 127.0.0.1:18090','PermitListen 127.0.0.1:18090 127.0.0.1:18091 127.0.0.1:22222')
if 'GatewayPorts no' not in s:s=s.replace('    AllowTcpForwarding remote','    GatewayPorts no\n    AllowTcpForwarding remote')
p.write_text(s)
p=Path('/var/lib/meeting-tunnel/.ssh/authorized_keys');s=p.read_text().replace('permitlisten="127.0.0.1:18090"','permitlisten="127.0.0.1:18090",permitlisten="127.0.0.1:18091",permitlisten="127.0.0.1:22222"');p.write_text(s)
PY
sshd -t
nginx -t
systemctl reload ssh
systemctl reload nginx
