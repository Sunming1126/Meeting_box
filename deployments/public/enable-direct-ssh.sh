set -eu
cp -a /etc/ssh/sshd_config.d/70-rk3588-meeting.conf /etc/ssh/sshd_config.d/70-rk3588-meeting.conf.before-direct
sed -i 's/127.0.0.1:22222/0.0.0.0:22222/g; s/GatewayPorts no/GatewayPorts clientspecified/g' /etc/ssh/sshd_config.d/70-rk3588-meeting.conf
sed -i 's/permitlisten="127.0.0.1:22222"/permitlisten="0.0.0.0:22222"/g' /var/lib/meeting-tunnel/.ssh/authorized_keys
sshd -t
systemctl reload ssh
