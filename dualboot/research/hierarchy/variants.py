# SPDX-License-Identifier: MIT
"""Emit synthetic fixed-width records with independent, byte-exact expectations."""
from compare import make
from vectors import cases, footer
import re
import struct
import sys


def emit(b, target=None):
    if len(b) != 885 or (target is not None and len(target) != 885):
        raise ValueError("record length")
    sys.stdout.buffer.write(bytes([int(target is not None)]) + b + (target or b""))


def record(body):
    if len(body) != 865:
        raise ValueError("bad fixture size")
    return body + struct.pack("<II", 865, sum(body)) + b"#BOOTCONFIG\n"


def all_cases():
    for text, result in cases():
        emit(footer(text), None if result else footer(re.sub(r"(?<![A-Za-z0-9])_b\b", "_a", text)))
    for label in ("ordinary", "child", "parent", "both", "storage", "opaque", "slot-child"):
        emit(make(label, "b"), make(label, "a") if label in ("ordinary", "child", "parent", "both") else None)
    data = make("both", "b")[:865].rstrip(b"\0\n") + b"\n"
    for size in range(866 - len(data)):
        body = data.ljust(865-size, b"\n") + bytes(size)
        emit(record(body), record(body.replace(b"_b\n", b"_a\n")))
    raw = data.ljust(864, b"\n") + b"\0"
    for i in range(863):
        emit(record(raw[:i] + b"\0" + raw[i+1:]))
    for leaf in ("other", "sku2", "revision_id", "new-field"):
        body = (data + f"androidboot.hardware.{leaf}=lab\n".encode()).ljust(865, b"\0")
        emit(record(body), record(body.replace(b"_b\n", b"_a\n")))
    for old, new in ((b"hardware=qcom\n", b"hardware_fake=qcom\n"),
                     (b"hardware=qcom\n", b"hardware=bad\n"),
                     (b"hardware.sku", b"hardware..sku"),
                     (b"hardware.sku", b"hardware.sku.deep"),
                     (b"hardware.sku", b"hardware.revision")):
        assert data.count(old) == 1
        emit(record(data.replace(old, new).ljust(865, b"\0")))
    for item in ("mode", "mode.other", "force_normal_boot.child", "slot.child", "bootmode",
                 "recovery", "boot_device", "android_dt_dir", "super_partition", "hardware",
                 "hardware.other.child", "hardware.sku.child", "hardware.sku", "force_recovery",
                 "slot_suffix", "slot_suffix.child", "boot_devices.child", "skip_initramfs",
                 "bootdevice", "bootdevice.alt", "fstab_suffix", "slot", "vendor..extra",
                 "x"*116):
        emit(record((data + f"androidboot.{item}=lab\n".encode()).ljust(865, b"\0")))
    for line in (b"# comment", b"kernel.root=unknown", b"init.opt=lab",
                 b"androidboot.x=one,two", b"androidboot.lab=", b"androidboot.lab=one;",
                 b"androidboot.hardware.sku:=lab", b"androidboot.hardware.sku+=lab"):
        emit(record((data + line + b"\n").ljust(865, b"\0")))
    blob = record(raw)
    for i in range(885):
        emit(blob[:i] + bytes([blob[i] ^ 1]) + blob[i+1:])


if __name__ == "__main__":
    all_cases()
