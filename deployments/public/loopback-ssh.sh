set -eu
sed -i 's/0.0.0.0:22222/127.0.0.1:22222/g; s/GatewayPorts clientspecified/GatewayPorts no/g' /etc/ssh/sshd_config.d/70-rk3588-meeting.conf
sed -i 's/0.0.0.0:22222/127.0.0.1:22222/g' /var/lib/meeting-tunnel/.ssh/authorized_keys
sshd -t
systemctl reload ssh
