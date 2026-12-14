#!/bin/bash
set -euo pipefail
[ "$EUID" -eq 0 ] || { echo 'Run with sudo'; exit 1; }
command -v nmcli >/dev/null || { echo 'Install NetworkManager first.'; exit 1; }
command -v dnsmasq >/dev/null || { echo 'Install dnsmasq-base first.'; exit 1; }
IFACE="${MEETING_WIFI_INTERFACE:-$(nmcli -t -f DEVICE,TYPE device status | awk -F: '$2=="wifi" {print $1; exit}')}"
[ -n "$IFACE" ] || { echo 'No Wi-Fi adapter detected'; exit 1; }
AP=$(LC_ALL=C nmcli -g WIFI-PROPERTIES.AP device show "$IFACE")
case "$AP" in yes|Yes) ;; *) echo "Adapter $IFACE does not report AP support"; exit 1;; esac
ROOT="$(realpath -m "${RK_MEETING_ROOT:-/opt/rk3588-meeting}")"
case "$ROOT" in /|/opt|/home|/usr|/var|/etc) echo 'Choose a dedicated installation directory'; exit 1;; esac
mkdir -p "$ROOT/config"
SSID="${MEETING_WIFI_SSID:-BoxMeeting-3588}"
PASSWORD="${MEETING_WIFI_PASSWORD:-}"
if [ -z "$PASSWORD" ] && [ -f "$ROOT/config/hotspot-password" ]; then PASSWORD=$(cat "$ROOT/config/hotspot-password"); fi
if [ -z "$PASSWORD" ]; then PASSWORD=$(od -An -N8 -tx1 /dev/urandom | tr -d ' \n'); fi
[ "${#PASSWORD}" -ge 8 ] && [ "${#PASSWORD}" -le 63 ] || { echo 'Wi-Fi password must contain 8 to 63 characters'; exit 1; }
PROFILE=rk3588-meeting-hotspot
if ! nmcli connection show "$PROFILE" >/dev/null 2>&1; then
 nmcli connection add type wifi ifname "$IFACE" con-name "$PROFILE" ssid "$SSID"
fi
nmcli connection modify "$PROFILE" connection.interface-name "$IFACE" 802-11-wireless.ssid "$SSID" \
 802-11-wireless.mode ap 802-11-wireless.band bg 802-11-wireless.channel 1 \
 802-11-wireless.powersave 2 wifi-sec.key-mgmt wpa-psk wifi-sec.psk "$PASSWORD" \
 802-11-wireless-security.proto rsn 802-11-wireless-security.pairwise ccmp \
 802-11-wireless-security.group ccmp 802-11-wireless-security.pmf 1 \
 ipv4.method shared ipv4.addresses 192.168.50.1/24 ipv6.method disabled \
 connection.autoconnect yes connection.autoconnect-priority 100
nmcli --wait 35 connection up "$PROFILE"
(umask 077; printf '%s\n' "$PASSWORD" > "$ROOT/config/hotspot-password")
echo "Wi-Fi: $SSID"
echo "Wi-Fi password: $PASSWORD"
echo "Saved at: $ROOT/config/hotspot-password"
echo 'Install the APK, join this Wi-Fi, keep connected without Internet, then open the App.'
echo 'The App auto-connects to 192.168.50.1:8091; no App connection code is required.'
