# SPDX-License-Identifier: MIT
"""Stage only a volatile systemd unit on a confirmed Linux launch."""
from pathlib import Path
from hashlib import sha256
import os

if not Path("/.dockerenv").exists() or not Path.cwd().name.startswith("menu48."):
    raise SystemExit("isolated build only")

def check(file,digest):
    if sha256(Path(file).read_bytes()).hexdigest()!=digest:
        raise ValueError(file)

check("files/init","bdc8690607d989945c91626b1b353fd354cb548d2114f75710f9baf08b7221e1")
check("files/bin/busybox","52151e7f322f926b64049cdaa1410dc3ea6485525e0624b05813791c219ae933")

unit="""[Unit]
Description=Prepare the next stock HyperOS boot after the menu confirmation
After=local-fs.target systemd-udev-trigger.service
Before=systemd-user-sessions.service
RequiresMountsFor=/var/lib
RefuseManualStop=yes
SuccessAction=reboot

[Service]
Type=oneshot
Environment=LC_ALL=C
ExecStartPre=/usr/bin/udevadm wait --initialized=no --timeout=15 /dev/bsg/ufs-bsg0 /dev/sde /dev/sda /sys/class/power_supply/qcom-battmgr-bat
ExecStart=/usr/local/lib/muyu-native/prepare-a --confirmed-a
Restart=no
TimeoutStartSec=infinity
StandardOutput=journal+console
StandardError=journal+console
"""
# The default path cannot create the unit. Failures leave Linux running.
snippet="""if [ "$#" -eq 1 ] && [ "$1" = --native-a ]; then
    (
        umask 077 &&
        grep -q '^tmpfs /run tmpfs ' /proc/mounts &&
        mkdir /run/muyu-native &&
        echo M48-confirmed-A > /run/muyu-native/confirmed-a &&
        umask 022 &&
        mkdir -p /run/systemd/system/multi-user.target.wants &&
        cp /muyu-native.service /run/systemd/system/muyu-native.service &&
        chmod 644 /run/systemd/system/muyu-native.service &&
        ln -s ../muyu-native.service /run/systemd/system/multi-user.target.wants/muyu-native.service
    ) && echo "<6>M48 staged native A" >/dev/kmsg || echo "<3>M48 no handoff, staying in Linux" >/dev/kmsg
fi

"""
p=Path("files/init")
start=p.read_text()
needle="# BusyBox mount implements"
if start.count(needle)!=1:
    raise ValueError("unexpected init")
p.write_text(start.replace(needle,snippet+needle))
Path("files/muyu-a").write_text("#!/bin/busybox sh\nexec /init --native-a\n")
Path("files/muyu-native.service").write_text(unit)
for name in ("muyu-a","muyu-native.service","init"):
    os.chmod("files/"+name,0o644 if name.endswith(".service") else 0o700)
