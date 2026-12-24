# SPDX-License-Identifier: MIT
"""Synthetic records only. Expected output is built independently of the C scanner."""
import re
import struct
import sys

BASE = ("androidboot.hardware=qcom\nandroidboot.slot_suffix=_b\n"
        "androidboot.force_normal_boot='0'\nandroidboot.boot_devices=lab-bus\n"
        "androidboot.bootdevice=lab-one\n")
SLOT = "androidboot.slot_suffix=_b\n"
ALT = BASE.replace(SLOT, '  androidboot.slot_suffix \t= "_b"  \n')
ORDER = BASE.replace(SLOT, "") + "androidboot.lab=first\nandroidboot.slot_suffix = '_b'\n"


def footer(s):
    data = s.encode().ljust(865, b"\n")
    if len(data) != 865:
        raise ValueError("size")
    return data + struct.pack("<II", 865, sum(data)) + b"#BOOTCONFIG\n"


def cases():
    # Walk every low byte of the sum, including a borrow into the next byte.
    for i in range(256):
        yield BASE + "androidboot.lab=" + "b"*i + "a"*(255-i) + "\n", 0
    for text in (BASE, ALT, ORDER, BASE.replace("'0'", '"0"')):
        yield text, 0
    for x in ("", "_b,_a", "_b # trailing", '"_b" #', '""', "'_b", '"_b\'',
              "_b;", "_b\r", "_b\x00", "_b\tandroidboot.extra=1", "_b\\", "{ _b }"):
        yield BASE.replace("_b\n", x+"\n"), 4
    for x in ("_a", "_B", "b", "_b2"):
        yield BASE.replace("_b\n", x+"\n"), 6
    for x in ("_b", "_a", '"_b"'):
        yield BASE + SLOT.replace("_b", x), 5
    for x in (":=", "+=", " {", " #", ";"):
        yield BASE.replace(SLOT, SLOT.replace("=", x)), 4
    for s in ("kernel.test=1", "init.test=1", "# "+SLOT, "androidboot { slot_suffix=_b; }",
              "androidboot..x=1", "androidboot.=1", "androidboot.lab.=1"):
        yield BASE + s + "\n", 4
    for s in ("hardware=other", "slot_suffix.lab=1", "hardware=qcom"):
        yield BASE + "androidboot." + s + "\n", 5
    for s in ("mode=charger", "mode=recovery", "mode=other", "bootmode=unknown", "recovery=1"):
        yield BASE + "androidboot." + s + "\n", 7
    for s in ("android_dt_dir=test", "slot=b", "fstab_suffix=qcom", "boot_device=q",
              "super_partition=lab", "force_recovery=1"):
        yield BASE + "androidboot." + s + "\n", 8
    yield BASE.replace("'0'", "1"), 7
    yield BASE.replace("qcom", "other"), 8
    for row in BASE.splitlines(True):
        yield BASE.replace(row, ""), 9


if __name__ == "__main__":
    out = sys.stdout.buffer
    for text, code in cases():
        out.write(bytes([code]) + footer(text))
        if not code:
            desired, hits = re.subn(r"(?<=_)b(?=[\x22\x27\s])", "a", text)
            if hits != 1:
                raise ValueError("expected one synthetic suffix")
            out.write(footer(desired))
    for i, code in [(0, 3), (864, 3), (865, 2), (868, 2), (869, 3), (872, 3), (873, 2), (884, 2)]:
        raw = bytearray(footer(BASE))
        raw[i] ^= 1
        out.write(bytes([code]) + raw)
