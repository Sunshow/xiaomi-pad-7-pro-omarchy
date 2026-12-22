#!/bin/bash
# Production initramfs for muyu. See NOTICE.md for upstream credits.
# Derived in part from yym108's kernel/build_initramfs.sh (GPL-2.0).
# Modified by Sunshow, 2026-12-22: UFS root, USB role changes, first boot report.
# The kernel has CONFIG_INITRAMFS_FORCE=y; kbuild turns this directory into the
# built-in initramfs (no external ramdisk needed; Android 15 GKI would otherwise
# override an external ramdisk from init_boot/vendor_boot).
#
# Boot flow: mount proc/sys/dev -> optional USB NCM+ACM gadget (debug) ->
# find UFS partition PARTNAME=linux -> mount btrfs subvol=@ at /mnt/newroot ->
# switch_root to the real Arch Linux ARM / Omarchy /sbin/init.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
FW_DIR="${FW_DIR:-$ROOT/inputs/firmware}"
BUSYBOX="${BUSYBOX:-$ROOT/inputs/busybox}"
OUT="${OUT:-$ROOT/build/initramfs}"

[[ -x "$BUSYBOX" ]] || { echo "missing busybox: $BUSYBOX" >&2; exit 1; }
[[ -d "$FW_DIR" ]] || { echo "missing firmware dir: $FW_DIR" >&2; exit 1; }

# Only create a new directory. Never remove an existing output tree.
umask 022
mkdir -p -- "$(dirname "$OUT")"
mkdir -- "$OUT" || { echo "choose a fresh OUT directory" >&2; exit 1; }
mkdir -p "$OUT"/{bin,sbin,etc,proc,sys,dev,mnt/newroot,tmp,run,var/log,var/lib/misc,lib/firmware}
mkdir -p "$OUT"/lib/firmware/ath12k/WCN7850/hw2.0 "$OUT"/lib/firmware/qca "$OUT"/lib/firmware/nanosic

# Supply firmware locally. Built-in drivers can probe before switch_root.
cp -a "$FW_DIR/." "$OUT/lib/firmware/"

cp "$BUSYBOX" "$OUT/bin/busybox"
chmod 755 "$OUT/bin/busybox"
cp "$ROOT/scripts/muyu-first-boot-report.sh" "$OUT/etc/muyu-first-boot-report.sh"

for cmd in sh ash mount umount switch_root mkdir mknod ls cat echo grep awk sed dmesg sleep \
           ip ifconfig udhcpd telnetd httpd ps kill reboot poweroff sync chmod chown ln rm cp mv \
           touch head tail wc uname dd tr basename readlink date cut od hexdump find stat seq free df \
           blkid mountpoint setsid cttyhack true false test printf usleep; do
  ln -sf /bin/busybox "$OUT/bin/$cmd"
done
ln -sf /bin/busybox "$OUT/sbin/init"

cat > "$OUT/init" <<'EOF'
#!/bin/busybox sh
# muyu-omarchy initramfs init
set -u
export PATH=/bin:/sbin:/usr/bin:/usr/sbin

# Debug watchdog: if the initramfs fails to reach switch_root within 45 s,
# force a reboot so the device exits a hung boot instead of sitting dark.
( sleep 45; echo "[muyu-initramfs] watchdog: rebooting after timeout" > /dev/console 2>/dev/null; /bin/busybox reboot -f ) &
WATCHDOG_PID=$!

mount -t proc proc /proc
mount -t sysfs sysfs /sys
mount -t devtmpfs devtmpfs /dev 2>/dev/null || true
mkdir -p /dev/pts /dev/shm /tmp /run /mnt/newroot /sys/kernel/config /sys/kernel/debug /var/log /var/lib/misc
mount -t devpts devpts /dev/pts 2>/dev/null || true
mount -t tmpfs -o size=256M tmpfs /tmp
# The mount moves into the real root. Only root may write its top level.
mount -t tmpfs -o mode=0755 tmpfs /run
mount -t configfs none /sys/kernel/config 2>/dev/null || true
mount -t debugfs none /sys/kernel/debug 2>/dev/null || true

echo "[muyu-initramfs] starting $(uname -r)"

setup_usb_gadget() {
    G=/sys/kernel/config/usb_gadget/g1
    [ -d /sys/kernel/config/usb_gadget ] || return 0
    mkdir -p "$G" 2>/dev/null || return 0
    echo 0x1d6b > "$G/idVendor" 2>/dev/null || true
    echo 0x0104 > "$G/idProduct" 2>/dev/null || true
    echo 0x0100 > "$G/bcdDevice" 2>/dev/null || true
    echo 0x0200 > "$G/bcdUSB" 2>/dev/null || true
    echo 0xEF > "$G/bDeviceClass" 2>/dev/null || true
    echo 0x02 > "$G/bDeviceSubClass" 2>/dev/null || true
    echo 0x01 > "$G/bDeviceProtocol" 2>/dev/null || true
    mkdir -p "$G/strings/0x409"
    echo "muyu-omarchy" > "$G/strings/0x409/serialnumber"
    echo "Xiaomi" > "$G/strings/0x409/manufacturer"
    echo "Pad 7 Pro Omarchy Linux" > "$G/strings/0x409/product"
    mkdir -p "$G/configs/c.1/strings/0x409"
    echo "CDC ACM + NCM" > "$G/configs/c.1/strings/0x409/configuration"
    echo 500 > "$G/configs/c.1/MaxPower"
    mkdir -p "$G/functions/acm.GS0"
    mkdir -p "$G/functions/ncm.usb0"
    echo "02:11:22:33:44:55" > "$G/functions/ncm.usb0/dev_addr"
    echo "02:11:22:33:44:56" > "$G/functions/ncm.usb0/host_addr"
    ln -sf "$G/functions/acm.GS0" "$G/configs/c.1/" 2>/dev/null || true
    ln -sf "$G/functions/ncm.usb0" "$G/configs/c.1/" 2>/dev/null || true
    i=0
    while [ $i -lt 30 ]; do
        [ -d /sys/class/udc/a600000.usb ] && break
        # With a keyboard attached the controller can already be in host mode.
        grep -qx host /sys/class/usb_role/*/role 2>/dev/null && break
        sleep 0.2
        i=$((i + 1))
    done
    if [ -d /sys/class/udc/a600000.usb ] && echo a600000.usb > "$G/UDC"; then
        echo "[muyu-initramfs] USB gadget UDC=a600000.usb"
    fi
    ip link set lo up 2>/dev/null || true
    if [ -d /sys/class/net/usb0 ]; then
        ip link set usb0 up 2>/dev/null || true
        ip addr add 172.16.42.1/24 dev usb0 2>/dev/null || true
        touch /var/lib/misc/udhcpd.leases
        cat > /etc/udhcpd.conf <<'DHCP'
start 172.16.42.2
end 172.16.42.10
interface usb0
lease_file /var/lib/misc/udhcpd.leases
opt subnet 255.255.255.0
opt lease 86400
DHCP
        udhcpd /etc/udhcpd.conf 2>/dev/null || true
    else
        # configfs requires an existing controller on the first bind. If boot
        # started in host mode, bind when DWC3 creates its gadget device. The
        # gadget core handles later role swaps. Only this boot needs these files.
        mkdir -p /run/udev/rules.d /run/systemd/network
        cat > /run/udev/rules.d/80-muyu-udc.rules <<'RULE'
ACTION=="add", SUBSYSTEM=="gadget", KERNELS=="a600000.usb", RUN+="/usr/bin/sh /run/muyu-bind-udc"
RULE
        cat > /run/muyu-bind-udc <<'BIND'
udc=/sys/kernel/config/usb_gadget/g1/UDC
[ -z "$(cat "$udc")" ] || exit 0
echo a600000.usb > "$udc"
BIND
        cat > /run/systemd/network/10-muyu-usb.network <<'NETWORK'
[Match]
Name=usb0
MACAddress=02:11:22:33:44:55

[Link]
RequiredForOnline=no

[Network]
Address=172.16.42.1/24
DHCPServer=yes

[DHCPServer]
PoolOffset=2
PoolSize=9
EmitRouter=no
EmitDNS=no
NETWORK
        echo "[muyu-initramfs] USB gadget deferred until device mode"
    fi
}

# Keep UFS link stable across s2idle/deep suspend
for f in /sys/devices/platform/soc@0/*ufshc*/spm_lvl /sys/bus/platform/devices/*ufshc*/spm_lvl; do
    [ -w "$f" ] && echo 1 > "$f" 2>/dev/null || true
done

setup_usb_gadget

boot_failure() {
    echo "[muyu-initramfs] boot failed, watchdog still active"
    if [ -e /dev/ttyGS0 ]; then
        echo "[muyu-initramfs] $1" > /dev/ttyGS0
    fi
    while true; do sleep 3600; done
}

# Locate the Linux partition by GPT partition label (PARTNAME=linux).
# Use shell expansion since the initramfs has no dirname symlink.
LINUX_DEV=""
i=0
while [ $i -lt 120 ]; do
    for uev in /sys/class/block/sd*/uevent; do
        [ -f "$uev" ] || continue
        if grep -q '^PARTNAME=linux$' "$uev" 2>/dev/null; then
            # OTG disks can also be named sd* and carry the same GPT label.
            case "$(readlink -f "$uev")" in
                */1d84000.ufshc/*) ;;
                *) continue ;;
            esac
            part=${uev%/uevent}
            LINUX_DEV="/dev/${part##*/}"
            break
        fi
    done
    [ -n "$LINUX_DEV" ] && [ -b "$LINUX_DEV" ] && break
    sleep 0.5
    i=$((i + 1))
done

if [ -z "$LINUX_DEV" ]; then
    echo "[muyu-initramfs] ERROR: partition PARTNAME=linux not found"
    dmesg | tail -n 40
    boot_failure "linux partition not found"
fi
echo "[muyu-initramfs] linux partition: $LINUX_DEV"

ok=0
i=0
while [ $i -lt 20 ]; do
    if mount -t btrfs -o rw,noatime,subvol=@ "$LINUX_DEV" /mnt/newroot 2>/dev/null; then
        ok=1
        break
    fi
    sleep 0.5
    i=$((i + 1))
done

if [ "$ok" != "1" ]; then
    echo "[muyu-initramfs] ERROR: failed to mount btrfs subvol=@ on $LINUX_DEV"
    dmesg | tail -n 60
    boot_failure "btrfs subvol=@ mount failed"
fi
echo "[muyu-initramfs] mounted $LINUX_DEV (btrfs subvol=@) at /mnt/newroot"

# Fallback: if the rootfs has no firmware yet, seed /usr/lib/firmware from initramfs.
if [ ! -e /mnt/newroot/usr/lib/firmware/adsp.mdt ] && [ ! -e /mnt/newroot/lib/firmware/adsp.mdt ]; then
    mkdir -p /mnt/newroot/usr/lib/firmware
    cp -a /lib/firmware/. /mnt/newroot/usr/lib/firmware/ 2>/dev/null || true
fi

if [ ! -x /mnt/newroot/usr/lib/systemd/systemd ] && [ ! -x /mnt/newroot/sbin/init ] && [ ! -L /mnt/newroot/sbin/init ]; then
    echo "[muyu-initramfs] ERROR: no /sbin/init or systemd in rootfs"
    ls -la /mnt/newroot | head -n 30
    boot_failure "systemd missing from rootfs"
fi

# Only a fresh installation has an empty machine-id. Keep the one-way
# validation report and its unit in tmpfs. No login or listener is installed.
if [ -e /dev/ttyGS0 ] && [ ! -s /mnt/newroot/etc/machine-id ]; then
    mkdir -p /run/systemd/system/graphical.target.wants
    cp /etc/muyu-first-boot-report.sh /run/muyu-first-boot-report.sh
    cat > /run/systemd/system/muyu-first-boot-report.service <<'UNIT'
[Unit]
Description=Report first boot status over the local USB serial port
After=muyu-firstboot.service greetd.service

[Service]
Type=simple
ExecStart=/usr/bin/bash /run/muyu-first-boot-report.sh
RuntimeMaxSec=100
StandardInput=null
UNIT
    ln -s ../muyu-first-boot-report.service /run/systemd/system/graphical.target.wants/
fi

# BusyBox mount implements MS_MOVE as "-o move". Moving /dev preserves
# devpts, and moving /sys preserves the gadget's configfs mount.
for dir in run sys proc dev; do
    mkdir -p "/mnt/newroot/$dir"
    if ! mount -o move "/$dir" "/mnt/newroot/$dir"; then
        echo "[muyu-initramfs] ERROR: cannot move /$dir"
        exit 1
    fi
done

echo "[muyu-initramfs] switch_root -> /mnt/newroot/sbin/init"
kill "$WATCHDOG_PID" 2>/dev/null || true
exec /bin/switch_root /mnt/newroot /sbin/init
EOF
chmod 755 "$OUT/init"
chmod 1777 "$OUT/tmp"

echo "initramfs root ready: $OUT"
du -sh "$OUT" "$OUT/lib/firmware"
find "$OUT" -maxdepth 1 -mindepth 1 -printf '  %f\n' 2>/dev/null || ls -la "$OUT"
