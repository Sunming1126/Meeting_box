set -eu
id rkbox >/dev/null 2>&1 || useradd --create-home --shell /bin/bash rkbox
install -d -m 700 -o rkbox -g rkbox /home/rkbox/.ssh
if [ ! -f /home/rkbox/.ssh/box_login ]; then
 runuser -u rkbox -- ssh-keygen -t ed25519 -N '' -f /home/rkbox/.ssh/box_login -C server-to-rk3588
fi
cat > /home/rkbox/.ssh/known_hosts <<'KEY'
[127.0.0.1]:22222 ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAICI067Tca2CzoGfX/hDa30d1LB7KYDJluqQWk+8lfnvE
KEY
chown rkbox:rkbox /home/rkbox/.ssh/known_hosts
chmod 600 /home/rkbox/.ssh/known_hosts
cat > /usr/local/bin/rkbox-login <<'WRAPPER'
#!/bin/bash
set -eu
args=(-o BatchMode=yes -o StrictHostKeyChecking=yes -o UserKnownHostsFile=/home/rkbox/.ssh/known_hosts -o IdentitiesOnly=yes -i /home/rkbox/.ssh/box_login -p 22222)
if [ -n "${SSH_ORIGINAL_COMMAND:-}" ]; then
 exec /usr/bin/ssh "${args[@]}" sinz@127.0.0.1 "$SSH_ORIGINAL_COMMAND"
else
 exec /usr/bin/ssh -tt "${args[@]}" sinz@127.0.0.1
fi
WRAPPER
chmod 755 /usr/local/bin/rkbox-login
cat > /etc/ssh/sshd_config.d/72-rkbox-login.conf <<'CONF'
Match User rkbox
    AuthenticationMethods password
    PasswordAuthentication yes
    KbdInteractiveAuthentication no
    ForceCommand /usr/local/bin/rkbox-login
    AllowTcpForwarding no
    AllowAgentForwarding no
    X11Forwarding no
    PermitTunnel no
    MaxAuthTries 3
Match all
CONF
sed -i 's/0.0.0.0:22222/127.0.0.1:22222/g; s/GatewayPorts clientspecified/GatewayPorts no/g' /etc/ssh/sshd_config.d/70-rk3588-meeting.conf
sed -i 's/permitlisten="0.0.0.0:22222"/permitlisten="127.0.0.1:22222"/g' /var/lib/meeting-tunnel/.ssh/authorized_keys
sshd -t
systemctl reload ssh
cat /home/rkbox/.ssh/box_login.pub
