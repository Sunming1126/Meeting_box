set -eu
id box-access >/dev/null 2>&1 || useradd --system --create-home --home-dir /var/lib/box-access --shell /usr/sbin/nologin box-access
install -d -m 700 -o box-access -g box-access /var/lib/box-access/.ssh
cat > /var/lib/box-access/.ssh/authorized_keys <<'KEY'
restrict,port-forwarding,permitopen="127.0.0.1:22222" ssh-rsa AAAAB3NzaC1yc2EAAAADAQABAAABgQDG6s2ydpXYJBSeDO322fXnwKVHfeA/g0Qkj1E4VkITOHH3m9B3rrkwZ8UQXrv2X+tL/X4uesgd4RBJwKid8CWRe1a5cSc3KI55Xe+5N5qEUozoJ58ZgCOKIsxk7L/pLx2E68P8oe0f3J79O1OMTWcfeF+rh3dqDHERCYAb2bonI430ayuWRXxyya/cxzKPGSjTT0CdVCdqK2OEl+5GK9iQmuv+icU9QKYTllNAGX4QvwJVpMUGv2DNnP2+LFceQX221k0F+kbHAb48ibze7K+MHVJ6w3xEv1Eus+VfW2f7Wa0fc0+D163w8/rbrhw1lpWcBs4BCmGxpapQPwWIobEzFrVADsXO/vqcGJiPO1it7BQqaX8SAHaShoGSX/PEkkLPvDiYCpZ1BzlNznGkGIvlHw6FEZ6dv6GjTrTT48UvYUW0U22gg7DmFQsf5PA4XK9xI4ohMCaqzPjQbXR0qXZEu3XA6+k+8WTupUfDGS0PrAZlO8m1xwDMuUpY4otGHwE= meeting-public-admin
KEY
chown box-access:box-access /var/lib/box-access/.ssh/authorized_keys
chmod 600 /var/lib/box-access/.ssh/authorized_keys
cat > /etc/ssh/sshd_config.d/71-rk3588-box-access.conf <<'CONF'
Match User box-access
    AuthenticationMethods publickey
    PasswordAuthentication no
    KbdInteractiveAuthentication no
    AllowTcpForwarding local
    PermitOpen 127.0.0.1:22222
    PermitTTY no
    X11Forwarding no
    AllowAgentForwarding no
    ForceCommand /usr/sbin/nologin
Match all
CONF
sshd -t
systemctl reload ssh
