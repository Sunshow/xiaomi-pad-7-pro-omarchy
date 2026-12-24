# SPDX-License-Identifier: MIT
"""Review only QEMU output from the memory experiments. No board connection."""
from pathlib import Path
import re
import sys

EFI = ("dt-gap", "dt-noefi", "efi-reserve")
IMAGE = ("native-full", "native-gap", "native-el1", "native-protect")
ERROR = {"busy-image": "Not Found", "busy-rd": "Not Found", "busy-tree": "Not Found",
         "bad-pair": "Compromised Data", "image-crc": "Compromised Data", "short-map": "Buffer Too Small"}


def require(condition, label):
    if not condition:
        raise ValueError(label)


def verify(root):
    sizes = {}
    for name in (*EFI, *IMAGE, *ERROR):
        result = root/name/"dual/result"
        report = (root/(name+".log")).read_text()
        serial = (result/"serial.log").read_text()
        require(report.count(f"PASS {name} ") == 1 and "confirmed #M23 banner, notes, /init" in report, name)
        require("Kernel panic" not in serial and "failed to detach" not in serial and
                serial.count("muyu: picker ") == 2 and serial.count("muyu: start 0") == 1, name)
        if name in ERROR:
            require("StartImage: "+ERROR[name] in serial and
                    "input B intact and all three ranges reclaimed" in serial and
                    "muyu: picker 3200x2136 timeout 0" in serial and "Booting Linux" not in serial and
                    "MUYU-STAGE" not in serial and "arm64 Image handoff" not in serial, name)
            require((result/"failed.png").read_bytes() != (result/"default.png").read_bytes(), name)
            print(name, "refused before exit", ERROR[name])
            continue
        require((result/"again.png").read_bytes() == (result/"default.png").read_bytes(), name)
        require("QMP match:" in report and "cfg=a early=a later=a current=a active=b sources=1" in serial and
                serial.count("muyu: picker 3200x2136 timeout 15") == 2, name)
        require(("bootconfig noefi lab.pad=" in serial) == (name == "dt-noefi"), name)
        require(("0x50000000 as EfiLoaderData" in serial) == (name in ("dt-gap", "dt-noefi", "native-gap")), name)
        if name in IMAGE:
            require("QMP verified arm64 Image and zero extension 35817984 36503552" in report and
                    "efi: UEFI not found" in serial and "EFI stub:" not in serial, name)
            el = "EL1" if name in ("native-el1", "native-protect") else "EL2"
            require("All CPU(s) started at "+el in serial, name)
        else:
            require("efi: EFI v2.70" in serial and "EFI stub: Exiting boot services" in serial, name)
        require(("nomap non-reusable original@b6000000" in serial) == (name == "native-protect"), name)
        (avail, total), = re.findall(r"Memory: (\d+)K/(\d+)K available", serial)
        require(int(total) == (2 if name == "native-gap" else 3) << 20, name)
        sizes[name] = int(avail)
        print(name, "available", avail, "total", total, "KiB")
    require(sizes["dt-noefi"] == sizes["dt-gap"] and
            sizes["dt-gap"] - sizes["efi-reserve"] > 1000000, "EFI contrast")
    require(sizes["native-el1"] - sizes["native-protect"] > 31000, "original window")
    print("PASS 7 boots with external reset, 6 pre-exit failures, 13 returns to Linux")


if __name__ == "__main__":
    verify(Path(sys.argv[1]))
