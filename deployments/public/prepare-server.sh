set -eu
export DEBIAN_FRONTEND=noninteractive
export NEEDRESTART_MODE=l
apt-get update -qq
apt-get install -y -qq nginx python3-venv apache2-utils
install -d -m 755 /opt/rk3588-public /var/www/rk3588-acme
python3 -m venv /opt/rk3588-public/venv
/opt/rk3588-public/venv/bin/pip -q install certbot
/opt/rk3588-public/venv/bin/certbot --version
/opt/rk3588-public/venv/bin/certbot --help all | grep -A 6 -E -- '--ip-address|--preferred-profile|--required-profile'
