# SPDX-License-Identifier: MIT
"""Test the real #M22 parser in QEMU using two inert ramdisks and fake parameters."""
import hashlib
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import zlib

from pack import require
from pack_m21 import checked

base = Path.cwd()
sample = sys.stdin.buffer.read(22334551)
require(len(sample) == 22334550, "input size")
vendor, generic, prefix = sample[:20026575], sample[20026575:-205], sample[-205:]
require([zlib.crc32(v) for v in [vendor, generic, prefix]] ==
        [0x458cb6d8, 0xf686d27f, 0x5d186de7], "payload selection")
text = prefix + b'\nandroidboot.slot_suffix="_b"\nandroidboot.force_normal_boot=1\n'
text = text.ljust(3239, b"\n")
rd = vendor + generic + text + struct.pack("<II", len(text), sum(text)) + b"#BOOTCONFIG\n"
require(len(rd) == 0x154d844, "length")
old = "e156b6c9066b49892a038c44712378f70ae7f3ea6c19ec0805aad00c925bd712"
report = bytearray(checked(Path("report21.bin").read_bytes(), 192, old))
struct.pack_into("<I", report, 116, zlib.crc32(rd))
s = Path("handoff_m22.py").read_text()
for before, after in [
    (old, hashlib.sha256(report).hexdigest()),
    ("d00f5f7bc62d5aede1e7a6f72bc72b8ffb37684fb19e6f70f81a3c15a8ffba1a", hashlib.sha256(rd).hexdigest()),
    ("parts = 17 if", "parts = 127 if"),
    ("vendor=0 stock=0 prefix=0 slotB={parts >> 4} normal=0 exact=0",
     "vendor=1 stock=1 prefix=1 slotB=1 normal=1 exact=1"),
]:
    require(s.count(before) == 1, before)
    s = s.replace(before, after)
with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    for path in base.iterdir():
        if path.name in ("report21.bin", "synthetic-ramdisk") or not path.is_file():
            continue
        if path.suffix in (".py", ".dtb", ".img", ".efi") or path.name == "synthetic-tree":
            (root/path.name).symlink_to(path)
    (root/"synthetic-ramdisk").write_bytes(rd)
    (root/"report21.bin").write_bytes(report)
    (root/"positive.py").write_text(s)
    subprocess.run([sys.executable, "-B", "positive.py", "el2", base/"v-stock"], cwd=root, check=True)
