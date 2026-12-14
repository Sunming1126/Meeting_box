set -eu
id meeting-tunnel >/dev/null 2>&1 || useradd --system --create-home --home-dir /var/lib/meeting-tunnel --shell /usr/sbin/nologin meeting-tunnel
install -d -m 700 -o meeting-tunnel -g meeting-tunnel /var/lib/meeting-tunnel/.ssh
cat >/var/lib/meeting-tunnel/.ssh/authorized_keys <<'EOF'
restrict,port-forwarding,permitlisten="127.0.0.1:18090" ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIBUrsM2+6XHtkD9GS5skJCsTLTMNekY83ZI6vW/BHMc2 rk3588-meeting-tunnel
EOF
chown meeting-tunnel:meeting-tunnel /var/lib/meeting-tunnel/.ssh/authorized_keys
chmod 600 /var/lib/meeting-tunnel/.ssh/authorized_keys
cat >/etc/ssh/sshd_config.d/70-rk3588-meeting.conf <<'EOF'
Match User meeting-tunnel
    ClientAliveInterval 20
    ClientAliveCountMax 2
    AuthenticationMethods publickey
    PasswordAuthentication no
    KbdInteractiveAuthentication no
    AllowTcpForwarding remote
    PermitListen 127.0.0.1:18090
    AllowAgentForwarding no
    X11Forwarding no
    PermitTTY no
    ForceCommand /usr/sbin/nologin
Match all
EOF
sshd -t
systemctl reload ssh
python3 - <<'PY'
import secrets,subprocess,os,json
p='/opt/rk3588-public/access.json'
if not os.path.exists(p):
 password=secrets.token_urlsafe(18)
 fd=os.open(p,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
 with os.fdopen(fd,'w') as f:json.dump({'url':'https://47.104.9.105/','username':'meeting','password':password},f)
else:
 with open(p) as f:password=json.load(f)['password']
subprocess.run(['htpasswd','-ciB','/etc/nginx/rk3588-meeting.htpasswd','meeting'],input=password+'\n',text=True,check=True,stdout=subprocess.DEVNULL)
os.chmod('/etc/nginx/rk3588-meeting.htpasswd',0o640)
PY
chown root:www-data /etc/nginx/rk3588-meeting.htpasswd
cat >/etc/nginx/sites-available/rk3588-meeting <<'EOF'
limit_req_zone $binary_remote_addr zone=meeting_rate:10m rate=8r/s;
server {
 listen 80;
 server_name 47.104.9.105;
 location /.well-known/acme-challenge/ { root /var/www/rk3588-acme; }
 location / { return 301 https://47.104.9.105$request_uri; }
}
server {
 listen 443 ssl;
 server_name 47.104.9.105;
 ssl_certificate /etc/letsencrypt/live/rk3588-meeting-ip/fullchain.pem;
 ssl_certificate_key /etc/letsencrypt/live/rk3588-meeting-ip/privkey.pem;
 ssl_protocols TLSv1.2 TLSv1.3;
 auth_basic "RK3588 private meeting";
 auth_basic_user_file /etc/nginx/rk3588-meeting.htpasswd;
 client_max_body_size 180k;
 limit_req zone=meeting_rate burst=30 nodelay;
 limit_req_status 429;
 add_header X-Content-Type-Options nosniff always;
 add_header Referrer-Policy same-origin always;
 add_header Permissions-Policy "microphone=(self), camera=()" always;
 location / {
  proxy_pass http://127.0.0.1:18090;
  proxy_set_header Host $host;
  proxy_set_header Authorization "";
  proxy_set_header X-Forwarded-Proto https;
  proxy_set_header X-Real-IP $remote_addr;
  proxy_http_version 1.1;
  proxy_buffering off;
  proxy_request_buffering off;
  proxy_connect_timeout 5s;
  proxy_read_timeout 180s;
  proxy_send_timeout 180s;
 }
}
EOF
nginx -t
systemctl reload nginx
cat >/etc/systemd/system/rk3588-cert-renew.service <<'EOF'
[Unit]
Description=Renew RK3588 public IP TLS certificate
[Service]
Type=oneshot
ExecStart=/opt/rk3588-public/venv/bin/certbot renew --cert-name rk3588-meeting-ip --quiet --deploy-hook "systemctl reload nginx"
EOF
cat >/etc/systemd/system/rk3588-cert-renew.timer <<'EOF'
[Unit]
Description=Check short-lived IP certificate every six hours
[Timer]
OnCalendar=*-*-* 00,06,12,18:00:00
RandomizedDelaySec=900
Persistent=true
[Install]
WantedBy=timers.target
EOF
systemctl daemon-reload
systemctl enable --now rk3588-cert-renew.timer
printf 'GATEWAY_CONFIGURED\n'
cat /etc/ssh/ssh_host_ed25519_key.pub
systemctl list-timers rk3588-cert-renew.timer --no-pager
