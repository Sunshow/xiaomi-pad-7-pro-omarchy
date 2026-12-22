#!/usr/bin/bash
# One-way status for a locally attached installer. Never read from the port.
# This unit runs from /run only on the first boot of a fresh rootfs.
export LC_ALL=C
exec > /dev/ttyGS0 2>&1
echo '=== muyu first boot ==='
uname -r
cat /proc/cmdline
cat /proc/1/comm
pacman -Q omarchy hyprland
findmnt -n -o SOURCE,FSTYPE,FSROOT /
df -B1 --output=size,used,avail /
grep MemTotal /proc/meminfo
systemctl show muyu-firstboot.service -p ActiveState -p Result
timeout 10 snapper -c root list --columns number,type
sshd -T | grep -E '^(passwordauthentication|pubkeyauthentication|authenticationmethods) '

# The compositor starts asynchronously after greetd. Observe its socket and
# the first stable systemd state without delaying any service.
for ((i=0; i<60; i++)); do
    state=$(systemctl is-system-running)
    if [[ $state != starting && $state != initializing ]] &&
        compgen -G '/run/user/*/hypr/*/.socket.sock' >/dev/null; then
        break
    fi
    sleep 1
done
echo "systemd=$state"
for unit in greetd NetworkManager bluetooth sshd; do
    echo "$unit=$(systemctl is-active "$unit.service")"
done
systemctl --failed --no-pager --plain --no-legend | awk '{print "failed=" $1}'
echo "Hyprland processes=$(pgrep -xc Hyprland)"
echo "Hyprland sockets=$(find /run/user -type s -name .socket.sock -path '*/hypr/*' | wc -l)"
for prop in status enabled modes; do
    echo "DSI $prop=$(head -n 1 /sys/class/drm/card*-DSI-1/$prop)"
done
echo "input devices=$(grep -c '^N:.*Novatek' /proc/bus/input/devices)"
echo "wireless interfaces=$(find /sys/class/net -name 'wl*' | wc -l)"
echo "Bluetooth controllers=$(find /sys/class/bluetooth -name 'hci*' | wc -l)"
echo "sound cards=$(find /sys/class/sound -name 'card*' | wc -l)"
cat /sys/class/power_supply/qcom-battmgr-bat/{capacity,status}
echo '=== muyu report end ==='
