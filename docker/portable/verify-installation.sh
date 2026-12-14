#!/bin/bash
set -euo pipefail
docker inspect -f 'Image={{.Config.Image}} Running={{.State.Running}} Health={{if .State.Health}}{{.State.Health.Status}}{{else}}not-configured{{end}}' rk3588-meeting
curl --fail --silent --show-error http://127.0.0.1:8091/health
printf '\n'
curl --fail --silent --show-error http://127.0.0.1:8080/health
printf '\n'
echo 'Hotspot (if configured):'
LC_ALL=C nmcli -f GENERAL.DEVICE,GENERAL.STATE,GENERAL.CONNECTION,IP4.ADDRESS device show
echo 'Wi-Fi client leases (NetworkManager):'
find /var/lib/NetworkManager -maxdepth 1 -name 'dnsmasq-*.leases' -exec cat {} \;
