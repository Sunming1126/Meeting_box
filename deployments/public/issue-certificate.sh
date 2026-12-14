set -eu
cat >/etc/nginx/sites-available/rk3588-meeting <<'EOF'
server {
 listen 80;
 server_name 47.104.9.105;
 location /.well-known/acme-challenge/ { root /var/www/rk3588-acme; }
 location / { return 503 "Meeting gateway is being configured.\n"; add_header Content-Type text/plain; }
}
EOF
ln -sf /etc/nginx/sites-available/rk3588-meeting /etc/nginx/sites-enabled/rk3588-meeting
nginx -t
systemctl reload nginx
printf 'rk3588-public-probe' >/var/www/rk3588-acme/probe.txt
mkdir -p /var/www/rk3588-acme/.well-known/acme-challenge
printf 'rk3588-public-probe' >/var/www/rk3588-acme/.well-known/acme-challenge/rk3588-probe
/opt/rk3588-public/venv/bin/certbot certonly --webroot -w /var/www/rk3588-acme --ip-address 47.104.9.105 --preferred-profile shortlived --cert-name rk3588-meeting-ip --non-interactive --agree-tos --register-unsafely-without-email
