# SPDX-License-Identifier: MIT
"""Check printed AOSP decisions against an independent Linux XBC parse."""
from pathlib import Path
import re
import subprocess
from compare import CASES

for case, (value, mask, force) in CASES.items():
    data = ("androidboot.hardware = \"muyu-lab\"\n"
            "androidboot.slot_suffix = \"_b\"\n"
            "androidboot.bootdevice = \"lab-device\"\n"
            "androidboot.boot_devices = \"lab-bus\"\n"
            "androidboot.force_normal_boot = " + value + "\n").encode().ljust(865, b"\n")
    got = int(subprocess.check_output(["./summary", "stdin"], input=data), 16)
    log = (Path("results")/(case+".log")).read_text()
    found, = re.findall(r"^MUYU-MODE dt=1 efi=0 force=([01]) ", log, re.M)
    if int(found) != force or got != (0x18a10 | (1+force)):
        raise ValueError(case)
    print(f"PASS {case} raw={mask} XBC={got:05x} GKI/AOSP force={found}")
