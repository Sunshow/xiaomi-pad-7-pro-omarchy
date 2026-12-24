# SPDX-License-Identifier: MIT
"""Validate private config handling with inert archives and synthetic boot keys."""
from hashlib import sha256
from pathlib import Path
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory
import zlib
from pack import require

CASES = {
    # arg tail, additional config, raw cmd/cfg, normalized, command detail
    "gap": ("", b"", 1, 0x401, 0x19010, 0),
    "quoted1": ("bootconfig init=/init", b"androidboot.force_normal_boot='1'\n", 0x801, 0x4583, 0x19a12, 0x11),
    "quoted0": ("bootconfig rdinit=/init", b"androidboot.force_normal_boot='0'\n", 0x801, 0x4583, 0x19a11, 0x14),
    "broken": ("init=/other", b"androidboot.force_normal_boot=\"unfinished\n", 0x801, 0x4583, 0x10000, 2),
    "ignored": ("rdinit=/other", b"kernel.test=DO_NOT_APPLY\ninit.test=DO_NOT_APPLY\n",
                0x801, 0x581, 0x1da10, 8),
    "charger": ("bootconfig", b"androidboot.mode=charger\n", 1, 0x5a9, 0x19a90, 0x10),
}


def digest(buf):
    return sha256(buf).hexdigest()


def swap(s, before, after):
    require(s.count(before) == 1, before)
    return s.replace(before, after)


def run(label, data):
    base = Path.cwd()
    vendor, generic, prefix = data[:20026575], data[20026575:-205], data[-205:]
    require(len(data) == 22334550 and [zlib.crc32(v) for v in [vendor, generic, prefix]] ==
            [0x458cb6d8, 0xf686d27f, 0x5d186de7], "stock parts")
    args, extra, cmd, cfg, xbc, detail = CASES[label]
    text = prefix + b'\nandroidboot.slot_suffix="_b"\n'
    if label != "gap":
        args = (args + " lab.pad=").ljust(1436, "z")
        text += b"androidboot.bootdevice=lab\nandroidboot.boot_devices=lab-bus\n"
    text = (text + extra).ljust(865, b"\n")
    rd = vendor + generic + bytes(2374) + text + struct.pack("<II", len(text), sum(text)) + b"#BOOTCONFIG\n"
    require(len(rd) == 22337604, "size")
    with TemporaryDirectory() as temp:
        root = Path(temp)
        for p in base.iterdir():
            if p.is_file() and (p.suffix in (".py", ".dtb", ".img", ".efi", ".toml", ".z") or p.name == "Image"):
                (root/p.name).symlink_to(p)
        images = ["synthetic-tree", "synthetic-ramdisk", "report21.bin"]
        tree = root/images[0]
        tree.write_bytes(Path(tree.name).read_bytes())
        if args:
            subprocess.run(["/usr/bin/fdtput", "-t", "s", tree, "/chosen", "bootargs", args], check=True)
        buf = bytearray(tree.read_bytes().ljust(0xef5cb, b"\0"))
        require(len(buf) == 0xef5cb, "tree")
        struct.pack_into(">I", buf, 4, len(buf))
        tree.write_bytes(buf)
        (root/images[1]).write_bytes(rd)
        record = bytearray(Path(images[2]).read_bytes())
        struct.pack_into("<II", record, 112, zlib.crc32(buf), zlib.crc32(rd))
        (root/images[2]).write_bytes(record)
        s = Path("handoff_m26.py").read_text()
        for name in images:
            s = swap(s, digest(Path(name).read_bytes()), digest((root/name).read_bytes()))
        for before, after in [
            ("parts = 17 if", "parts = 31 if"),
            ("expected_check | parts << 16", "expected_check | parts << 16 | (2374 | 865 << 15 | 1 << 30) << 32"),
            ("vendor=0 stock=0 prefix=0 slotB={parts >> 4} normal=0 exact=0",
             "vendor=1 stock=1 prefix=1 slotB=1 normal=0 exact=0"),
            ("gap=0 cfg=0 zero=0 page=0", "gap=2374 cfg=865 zero=1 page=0"),
            ("(1, 1, 0) if valid", f"({len(args)+1}, {cmd}, {cfg}) if valid"),
            ("expect_xbc, expect_extra = 0, 0", f"expect_xbc, expect_extra = {xbc}, {detail}"),
            ("    for msg in expected:", '''    require(b"DO_NOT_APPLY" not in messages and b"lab.pad=" not in messages,
            "foreign options in Linux log")
    for msg in expected:'''),
        ]:
            s = swap(s, before, after)
        (root/"observe.py").write_text(s)
        subprocess.run([sys.executable, "-Bu", "observe.py", "el2", base/("v-"+label)], cwd=root, check=True)


if __name__ == "__main__":
    run(sys.argv[1], sys.stdin.buffer.read(22334551))
