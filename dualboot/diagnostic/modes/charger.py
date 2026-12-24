# SPDX-License-Identifier: MIT
"""Use only artificial command line and config, observe the actual Linux EFI stub."""
import hashlib
from pathlib import Path
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory
import zlib

from pack import require

base = Path.cwd()
args = "console=tty0 androidboot.mode=charger androidboot.bootdevice=example"
cfg = b'androidboot.slot_suffix="_b"\nandroidboot.boot_devices="example"\n'
footer = cfg + struct.pack("<II", len(cfg), sum(cfg)) + b"#BOOTCONFIG\n"
with TemporaryDirectory() as wd:
    root = Path(wd)
    for path in base.iterdir():
        if path.name in ("synthetic-tree", "synthetic-ramdisk", "report21.bin") or not path.is_file():
            continue
        if path.suffix in (".py", ".dtb", ".img", ".efi", ".toml", ".z") or path.name == "Image":
            (root/path.name).symlink_to(path)
    tree = root/"synthetic-tree"
    tree.write_bytes(Path(tree.name).read_bytes())
    subprocess.run(["/usr/bin/fdtput", "-t", "s", tree, "/chosen", "bootargs", args], check=True)
    data = bytearray(tree.read_bytes().ljust(0xef5cb, b"\0"))
    require(len(data)==0xef5cb, "synthetic tree")
    struct.pack_into(">I", data, 4, len(data))
    tree.write_bytes(data)
    ramdisk = root/"synthetic-ramdisk"
    ramdisk.write_bytes(bytes(0x154d844-len(footer)) + footer)
    report = root/"report21.bin"
    rec = bytearray(Path(report.name).read_bytes())
    struct.pack_into("<II", rec, 112, zlib.crc32(data), zlib.crc32(ramdisk.read_bytes()))
    report.write_bytes(rec)
    run = Path("handoff_m25.py").read_text()
    for new in (tree, ramdisk, report):
        old = hashlib.sha256(Path(new.name).read_bytes()).hexdigest()
        require(run.count(old) == 1, new.name)
        run = run.replace(old, hashlib.sha256(new.read_bytes()).hexdigest())
    require(run.count("(1, 1, 0) if valid") == 1, "fields")
    run = run.replace("(1, 1, 0) if valid", f"({len(args)+1}, 0xa9, 0x501) if valid")
    (root/"charging.py").write_text(run)
    subprocess.run([sys.executable, "-Bu", "charging.py", "el2", base/"v-charger"], cwd=root, check=True)
