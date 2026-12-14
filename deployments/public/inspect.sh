set -eu
printf 'Existing services\n'
systemctl list-units --type=service --state=running --no-pager | grep -E 'frp|node|nginx|caddy|apache' || true
printf 'Firewall\n'
ufw status || true
printf 'Python support\n'
python3 -m pip --version || true
printf 'HTTP ports\n'
ss -lnt '( sport = :80 or sport = :443 )'
printf 'SSH tunnel prerequisites\n'
sshd -T | grep -E 'allowtcpforwarding|gatewayports|permitlisten|pubkeyauthentication'
