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

from mixed28 import CASES as PREVIOUS, EXPECTED as OLD_FLAGS, FULL, digest, swap

BARE = b"androidboot.force_normal_boot=0\n"
ORDINAL = BARE + b"".join(f"androidboot.lab{i}=1\n".encode() for i in range(8))
SKU = b"androidboot.hardware.sku=lab\n"
TAIL = {"bare": (BARE, 1), "hwsku": (ORDINAL + SKU, 1),
        "hwnul": (ORDINAL + b"androidboot.hardware.component=lab\n", 4),
        "hwrev": (ORDINAL + b"androidboot.hardware.revision=lab\n", 1),
        "hwrepeat": (ORDINAL + SKU * 2, 1),
        "hwdepth": (ORDINAL + b"androidboot.hardware.x.y=lab\n", 1),
        "slothazard": (BARE + b"androidboot.slot_suffix.child=lab\n", 1),
        "inside": (ORDINAL + SKU + b"\0androidboot.hidden=1\n", 1)}


def body(prefix, label):
    extra, zeros = TAIL[label] if label in TAIL else (PREVIOUS[label][1], 0)
    text = prefix + b"\nandroidboot.slot_suffix=_b\n"
    if label != "gap":
        text += b"androidboot.bootdevice=lab\nandroidboot.boot_devices=lab-bus\n"
    return (text + extra).ljust(865-zeros, b"\n") + bytes(zeros)

# (status, value rows, parents, children). The legacy checker is independent:
# it reports the first parent/child even if a later duplicate makes XBC fail.
VIEWS = {
    "gap": (9, 7, 0, 0), "quoted1": (8, 10, 0, 0), "broken": (4, 0, 0, 0),
    "ignored": (6, 9, 0, 0), "charger": (8, 10, 0, 0), "comment": (6, 10, 0, 0),
    "dupslot": (4, 0, 0, 0), "dupparent": (11, 11, 0x200, 0), "dupunknown": (4, 0, 0, 0),
    "hwsku": (0, 19, 0x100, 1), "hwnul": (0, 19, 0x100, 4), "hwrev": (0, 19, 0x100, 2),
    "hwrepeat": (4, 0, 0, 0), "hwdepth": (11, 19, 0x100, 4), "slothazard": (11, 11, 2, 0),
    "inside": (3, 0, 0, 0),
}
for key in ("plain", "quoted0", "tree", "line", "redirect", "both", "bare"):
    VIEWS[key] = (0, 10, 0, 0)
CASES, EXPECTED = dict(PREVIOUS), dict(OLD_FLAGS)
for key, (extra, _) in TAIL.items():
    xbc = 0x10000 if key in ("hwrepeat", "inside") else 0x19a11
    CASES[key] = (FULL, extra, 0x801, 0x4583, xbc, 0x11)
    EXPECTED[key] = (1, 1, 4 if key == "bare" else 5,
                     {"bare": 0, "slothazard": 0x2286f1}.get(key, 0x2480f8), 0)


def run(label, data):
    require(CASES.keys() == EXPECTED.keys() == VIEWS.keys() and label in CASES, "test case")
    base = Path.cwd()
    require(digest(Path("/usr/bin/fdtput").read_bytes()) ==
            "bd712844d309ce60557a024ce5781a5e83c7291e7fc9e34df94740a32295637f", "fdtput")
    require(digest(Path("handoff_m29.py").read_bytes()) ==
            "efff9759da0e1f297d1e80cbff248174e84590f13ab9074a6a2960eb72160bd5", "harness")
    dtbits, cmdbits, expected_trial, expected_duplicate, shadow = EXPECTED[label]
    zeros = TAIL[label][1] if label in TAIL else 0
    status, rows, parents, children = VIEWS[label]
    shape = 1 if zeros else {"gap": 0, "charger": 0, "ignored": 0, "comment": 0x28}.get(label, 0x20)
    vendor, generic, prefix = data[:20026575], data[20026575:-205], data[-205:]
    require(len(data) == 22334550 and [zlib.crc32(v) for v in [vendor, generic, prefix]] ==
            [0x458cb6d8, 0xf686d27f, 0x5d186de7], "stock parts")
    args, extra, cmd, cfg, xbc, cmdextra = CASES[label]
    if label != "gap":
        args = (args + " lab.pad=").ljust(1436, "z")
    text = body(prefix, label)
    require(len(text) == 865 and len(text) - len(text.rstrip(b"\0")) == zeros, "trailer length")
    view = (f"M29 view={status:02x} zeros={zeros} rows={rows} parents={parents:04x} "
            f"children={children:x} pair={xbc:05x}/{0x19a09 if status == 0 else 0:05x}")
    require(shape == (int(b"\0" in text) | (0x20 if b"'" in text or b'"' in text else 0) |
                      (0x08 if b"#" in text else 0)), "fixture shape")
    rd = vendor + generic + bytes(2374) + text + struct.pack("<II", len(text), sum(text)) + b"#BOOTCONFIG\n"
    require(len(rd) == 22337604, "size")
    with TemporaryDirectory() as temp:
        root = Path(temp)
        for p in base.iterdir():
            if p.is_file() and (p.suffix in (".py", ".dtb", ".img", ".efi", ".toml", ".z") or p.name in ("Image", "System.map")):
                (root/p.name).symlink_to(p)
        images = ["synthetic-tree", "synthetic-ramdisk", "report21.bin"]
        tree = root/images[0]
        tree.write_bytes(Path(tree.name).read_bytes())
        if args:
            subprocess.run(["/usr/bin/fdtput", "-t", "s", tree, "/chosen", "bootargs", args], check=True)
        if label in ("tree", "both"):
            for node, key, value in [("", "compatible", "android,firmware"),
                                     ("", "slot_suffix", "_b"), ("/fstab", "compatible", "android,fstab")]:
                subprocess.run(["/usr/bin/fdtput", "-p", "-t", "s", tree,
                                "/firmware/android"+node, key, value], check=True)
        buf = bytearray(tree.read_bytes().ljust(0xef5cb, b"\0"))
        require(len(buf) == 0xef5cb, "tree")
        struct.pack_into(">I", buf, 4, len(buf))
        tree.write_bytes(buf)
        (root/images[1]).write_bytes(rd)
        record = bytearray(Path(images[2]).read_bytes())
        struct.pack_into("<II", record, 112, zlib.crc32(buf), zlib.crc32(rd))
        (root/images[2]).write_bytes(record)
        s = Path("handoff_m29.py").read_text()
        for name in images:
            s = swap(s, digest(Path(name).read_bytes()), digest((root/name).read_bytes()))
        for before, after in [
            ("M29 view=ff zeros=0 rows=0 parents=0000 children=0 pair=00000/00000", view),
            ('            checked_clear = True', """            for name, addr in (("synthetic-tree", 0xb68b0000),
                               ("synthetic-ramdisk", 0xb6ab1000)):
                before = Path(name).read_bytes()
                require(snapshot(addr, len(before), True) == before, "original data changed")
            print("original DT and both archives, gap and B trailer byte-identical")
            checked_clear = True"""),
            ("parts = 17 if expected_check == 0x2103 else 0",
             f"parts = {15 if label == 'dupslot' else 31} if expected_check == 0x2103 else 0"),
            ("require(check == (expected_check | parts << 16), \"post-EFI CRC and parts\")",
             f"info = {0 if label == 'dupslot' else (2374 | 865 << 15 | 1 << 30)}\n"
             "            expected_layout = expected_check | parts << 16 | info << 32\n"
             "            print(\"layout actual\", hex(check), \"expected\", hex(expected_layout), flush=True)\n"
             "            require(check == expected_layout, \"post-EFI CRC, parts and layout\")"),
            ("vendor=0 stock=0 prefix=0 slotB={parts >> 4} normal=0 exact=0",
             "vendor=1 stock=1 prefix=1 slotB={parts >> 4 & 1} normal=0 exact=0"),
            ("gap=0 cfg=0 zero=0 page=0",
             f"gap={0 if label == 'dupslot' else 2374} cfg={0 if label == 'dupslot' else 865} zero={0 if label == 'dupslot' else 1} page=0"),
            ("(1, 1, 0) if valid", f"({len(args)+1}, {cmd}, {cfg}) if valid"),
            ("expect_xbc, expect_extra = 0, 0", f"expect_xbc, expect_extra = {xbc}, {cmdextra}"),
            ("tree, line, shape, trial, detail, shadow = int(valid), int(valid), 0, 255, 0, 0",
             f"tree, line, shape, trial, detail, shadow = {dtbits}, {cmdbits}, {shape}, {expected_trial}, {expected_duplicate}, {shadow}"),
            ("    for msg in expected:", '''    require(b"DO_NOT_APPLY" not in messages and b"lab.pad=" not in messages,
            "foreign options in Linux log")
    for msg in expected:'''),
        ]:
            s = swap(s, before, after)
        (root/"observe.py").write_text(s)
        subprocess.run([sys.executable, "-Bu", "observe.py", "el2", base/("v-"+label)], cwd=root, check=True)


if __name__ == "__main__":
    run(sys.argv[1], sys.stdin.buffer.read(22334551))
