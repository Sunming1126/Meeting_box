set -eu
# Restore a traditional tray icon compatible with the UKUI panel.
cp -n /home/sinz/.config/autostart/nm-applet.desktop /home/sinz/.config/autostart/nm-applet.desktop.before-tray-fix 2>/dev/null || true
sed -i 's/^Exec=nm-applet --indicator$/Exec=nm-applet/' /home/sinz/.config/autostart/nm-applet.desktop
pkill -u sinz -x nm-applet || true
runuser -u sinz -- env DISPLAY=:0 XAUTHORITY=/home/sinz/.Xauthority DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus sh -c 'nohup nm-applet >/tmp/rk3588-network-applet.log 2>&1 </dev/null &'
sleep 2
pgrep -a -u sinz -x nm-applet
cat /tmp/rk3588-network-applet.log
nmcli -c no -f IN-USE,SSID,SIGNAL,SECURITY device wifi list ifname wlan0 --rescan yes
