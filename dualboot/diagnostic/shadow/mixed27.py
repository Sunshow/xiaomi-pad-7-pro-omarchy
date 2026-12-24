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


FULL = "init=/init bootconfig"
FORCE = b"androidboot.force_normal_boot='0'\n"
CASES.update({
    "plain": (FULL, FORCE, 0x801, 0x4583, 0x19a11, 0x11),
    "tree": (FULL, FORCE, 0x801, 0x4583, 0x19a11, 0x11),
    "line": (FULL + " androidboot.slot_suffix=_b", FORCE, 0xc01, 0x4583, 0x19a11, 0x11),
    "redirect": (FULL + " androidboot.android_dt_dir=/fixture", FORCE, 0xa01, 0x4583, 0x19a11, 0x11),
    "both": (FULL + " androidboot.slot_suffix=_b", FORCE, 0xc01, 0x4583, 0x19a11, 0x11),
    # Legacy mode_flags sees a second slot in a comment. XBC ignores it.
    "comment": (FULL, FORCE + b"# androidboot.slot_suffix=_a\n", 0x801, 0xc583, 0x19a11, 0x11),
})
# Tree/command flags are independent of the diagnostic-only copy.
EXPECTED = {
    "gap": (1, 1, 9, 0), "quoted1": (1, 1, 7, 0), "quoted0": (1, 0x1001, 0, 0x19a09),
    "broken": (1, 1, 4, 0), "ignored": (1, 0x1001, 4, 0), "charger": (1, 1, 7, 0),
    "plain": (1, 1, 0, 0x19a09), "tree": (0x1f, 1, 0, 0x19a09),
    "line": (1, 3, 0, 0x19a09), "redirect": (1, 0x11, 0, 0x19a09),
    "both": (0x1f, 3, 0, 0x19a09), "comment": (1, 1, 4, 0),
}


def digest(buf):
    return sha256(buf).hexdigest()


def swap(s, before, after):
    require(s.count(before) == 1, before)
    return s.replace(before, after)


def run(label, data):
    base = Path.cwd()
    require(digest(Path("/usr/bin/fdtput").read_bytes()) ==
            "bd712844d309ce60557a024ce5781a5e83c7291e7fc9e34df94740a32295637f", "fdtput")
    require(digest(Path("handoff_m27.py").read_bytes()) ==
            "ad37f82e7ab014fa2b07ee4fd7d15c1385be3a2c2e3f244af096eb51b84faa16", "harness")
    dtbits, cmdbits, trial, copy = EXPECTED[label]
    shape = 40 if label == "comment" else 32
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
        s = Path("handoff_m27.py").read_text()
        for name in images:
            s = swap(s, digest(Path(name).read_bytes()), digest((root/name).read_bytes()))
        for before, after in [
            ("int(valid), int(valid), 0, 255, 0", f"{dtbits}, {cmdbits}, {shape}, {trial}, {copy}"),
            ('            checked_clear = True', """            for name, addr in (("synthetic-tree", 0xb68b0000),
                               ("synthetic-ramdisk", 0xb6ab1000)):
                before = Path(name).read_bytes()
                require(snapshot(addr, len(before), True) == before, "original data changed")
            print("original DT and both archives, gap and B trailer byte-identical")
            checked_clear = True"""),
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
