# SPDX-License-Identifier: MIT
"""Validate private config handling with inert archives and synthetic boot keys."""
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


SOURCE = {
    "super": "super_partition=super", "ordinary": "bootmode=normal",
    "ufs": "fstab_suffix=ufs", "default": "fstab_suffix=default",
    "no-recovery": "recovery=0", "no-force": "force_recovery=0",
    "other": "super_partition=other", "alias-slot": "slot=b",
    "layer": "super_partition.extra=lab", "contradiction": "force_recovery=1",
}
for lab, entry in SOURCE.items():
    padding = b"".join(f"androidboot.x{i}=1\n".encode() for i in range(9))
    TAIL[lab] = (ORDINAL + SKU + padding + f"androidboot.{entry}\n".encode(), 1)
for lab in ("dynamic", "dynbad"):
    TAIL[lab] = TAIL["hwsku"]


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



for label in SOURCE:
    VIEWS[label] = (8, 29, 0x100, 1)
for label in ("dynamic", "dynbad"):
    VIEWS[label] = VIEWS["hwsku"]

# Recorded using the host XBC library and test_attribute.c. The guest runs
# the parser in the kernel. Do not derive expectations from guest output.
SURVEY = {
    "gap": "00 7 0102 0000 0000 0000 00 0000000a00000040 ff 00000/00000",
    "quoted1": "00 10 0706 0000 0000 0000 00 0000000a00000240 ff 00000/00000",
    "quoted0": "00 10 0706 0000 0000 0000 00 0000000a00000140 ff 00000/00000",
    "broken": "01 0 0000 0000 0000 0000 00 0000000000000000 ff 00000/00000",
    "ignored": "04 11 0702 0000 0000 0000 00 0000000a00000040 ff 00000/00000",
    "charger": "00 10 070a 0000 0000 0000 00 0000000a00009040 ff 00000/00000",
    "plain": "00 10 0706 0000 0000 0000 00 0000000a00000140 ff 00000/00000",
    "tree": "00 10 0706 0000 0000 0000 00 0000000a00000140 ff 00000/00000",
    "line": "00 10 0706 0000 0000 0000 00 0000000a00000140 ff 00000/00000",
    "redirect": "00 10 0706 0000 0000 0000 00 0000000a00000140 ff 00000/00000",
    "both": "00 10 0706 0000 0000 0000 00 0000000a00000140 ff 00000/00000",
    "comment": "00 10 0706 0000 0000 0000 00 0000000a00000140 ff 00000/00000",
    "dupslot": "01 0 0000 0000 0000 0000 00 0000000000000000 ff 00000/00000",
    "dupparent": "00 11 0706 0200 0000 0000 00 0000000a00000140 ff 00000/00000",
    "dupunknown": "01 0 0000 0000 0000 0000 00 0000000000000000 ff 00000/00000",
    "bare": "00 10 0706 0000 0000 0000 00 0000000a00000140 ff 00000/00000",
    "hwsku": "00 19 0706 0100 0000 0000 00 0000000a00000140 ff 00000/00000",
    "hwnul": "00 19 0706 0100 0000 0000 00 0000000a00000140 ff 00000/00000",
    "hwrev": "00 19 0706 0100 0000 0000 00 0000000a00000140 ff 00000/00000",
    "hwrepeat": "01 0 0000 0000 0000 0000 00 0000000000000000 ff 00000/00000",
    "hwdepth": "00 19 0706 0100 0000 0000 00 0000000a00000140 ff 00000/00000",
    "slothazard": "00 11 0706 0002 0000 0000 00 0000000a00000140 ff 00000/00000",
    "inside": "01 0 0000 0000 0000 0000 00 0000000000000000 ff 00000/00000",
    "super": "00 29 1706 0100 1000 0000 00 000b000a00000140 00 19a11/19a09",
    "ordinary": "00 29 0726 0100 0020 0000 00 0000000a00700140 00 19a11/19a09",
    "ufs": "00 29 0786 0100 0080 0000 00 0000000ad0000140 00 19a11/19a09",
    "default": "00 29 0786 0100 0080 0000 00 0000000ac0000140 00 19a11/19a09",
    "no-recovery": "00 29 0716 0100 0010 0000 00 0000000a00010140 00 19a11/19a09",
    "no-force": "00 29 2706 0100 2000 0000 00 0010000a00000140 00 19a11/19a09",
    "other": "00 29 1706 0100 0000 0000 00 0000000a00000140 ff 00000/00000",
    "alias-slot": "00 29 0707 0100 0000 0000 00 0000000a00000146 ff 00000/00000",
    "layer": "00 29 0706 1100 0000 0000 00 0000000a00000140 ff 00000/00000",
    "contradiction": "00 29 2706 0100 0000 0000 00 0020000a00000140 ff 00000/00000",
    "dynamic": "00 19 0706 0100 0000 0000 00 0000000a00000140 ff 00000/00000",
    "dynbad": "00 19 0706 0100 0000 0000 00 0000000a00000140 ff 00000/00000",
}


PROFILES = ("profile31", "reverse31", "moved31", "noalign31", "flag31", "twin31",
            "full32", "narrow32", "badend32", "offline32", "nohost32", "unlink32")
for key in PROFILES:
    for table in (TAIL, CASES, VIEWS, EXPECTED, SURVEY):
        table[key] = table["default"]


def profile(path, label):
    import json
    raw = Path("geometry.json").read_bytes()
    require(digest(raw)=="51e94b8f36cd499a6e4956735e1d717c8ea78688ca4a2eba09b110c6717db12e", "geometry")
    rows = json.loads(raw)
    mask = 0xfff
    # Keep all six aggregate counters unchanged except when explicitly varied.
    if label == "reverse31":
        rows.reverse()
    if label == "moved31":
        rows[0][2] = 4096
        rows[0][3] -= 4096
        mask = 0x1ffe
    if label == "noalign31":
        rows[0][1] = 1
        mask = 0x1ffe
    if label == "flag31":
        rows[4][6], rows[3][6] = 1, 0
        mask = 0x1fe7
    if label == "twin31":
        rows[11][1] = 0x200000
        mask = 0x17ff

    def cells(value):
        return value >> 32, value & 0xffffffff

    for i, (size, align, base, span, nm, reuse, cma) in enumerate(rows):
        def put(key, *args):
            subprocess.run(["/usr/bin/fdtput", "-p", "-t", "x", path,
                            f"/reserved-memory/ref{i:02d}", key,
                            *(f"{n:x}" for n in args)], check=True)
        put("size", *cells(size))
        if align > 1:
            put("alignment", *cells(align))
        put("alloc-ranges", *cells(base), *cells(span))
        for present, key in [(nm, "no-map"), (reuse, "reusable"), (cma, "linux,cma-default")]:
            if present:
                put(key)
    if label.endswith("32"):
        host, phy = "/soc/ufshc@1d84000", "/soc/ufsphy_mem@1d80000"
        def put32(node, key, kind, *args):
            subprocess.run(["/usr/bin/fdtput", "-p", "-t", kind, path, node, key, *args], check=True)
        put32(host, "compatible", "s", "qcom,ufshc")
        put32(phy, "compatible", "s", "qcom,ufs-phy-qmp-v4-cliffs")
        put32(host, "status", "s", "disabled" if label == "nohost32" else "okay")
        put32(phy, "status", "s", "disabled" if label == "offline32" else "ok")
        put32(host, "phys", "x", "2" if label == "unlink32" else "1")
        put32(phy, "phandle", "x", "1")
        put32(phy, "#phy-cells", "x", "0")
        if label == "narrow32":
            put32("/chosen", "linux,initrd-start", "x", "b6ab1000")
            put32("/chosen", "linux,initrd-end", "x", "b7ffe844")
        if label == "badend32":
            put32("/chosen", "linux,initrd-end", "x", "0", "b7ffe845")
    return mask


def allocations(path, bad):
    def prop(node, name, *words):
        subprocess.run(["/usr/bin/fdtput", "-p", "-t", "x", path, "/reserved-memory/"+node,
                        name, *(f"{n:x}" for n in words)], check=True)

    prop("any", "size", 0, 0x2000)
    prop("any", "alignment", 0, 0x1800 if bad else 0x1000)
    prop("any", "no-map")
    prop("pool", "size", 0, 0x1000)
    prop("pool", "alloc-ranges", 0, 0xb8000000, 0, 0x800 if bad else 0x4000)
    prop("pool", "reusable")


def run(label, data):
    require(CASES.keys() == EXPECTED.keys() == VIEWS.keys() and label in CASES, "test case")
    base = Path.cwd()
    require(digest(Path("/usr/bin/fdtput").read_bytes()) ==
            "bd712844d309ce60557a024ce5781a5e83c7291e7fc9e34df94740a32295637f", "fdtput")
    require(digest(Path("handoff_m32.py").read_bytes()) ==
            "f5bc84874b9fb576a238e797895e2aa608f6206bafda41d624d76da1ca6ca888", "harness")
    dtbits, cmdbits, expected_trial, expected_duplicate, shadow = EXPECTED[label]
    zeros = TAIL[label][1] if label in TAIL else 0
    status, rows, parents, children = VIEWS[label]
    shape = 1 if zeros else {"gap": 0, "charger": 0, "ignored": 0, "comment": 0x28}.get(label, 0x20)
    vendor, generic, prefix = data[:20026575], data[20026575:-205], data[-205:]
    require(len(data) == 22334550 and [zlib.crc32(v) for v in [vendor, generic, prefix]] ==
            [0x458cb6d8, 0xf686d27f, 0x5d186de7], "stock parts")
    args, _, cmd, cfg, xbc, cmdextra = CASES[label]
    if label != "gap":
        args = (args + " lab.pad=").ljust(1436, "z")
    text = body(prefix, label)
    require(len(text) == 865 and len(text) - len(text.rstrip(b"\0")) == zeros, "trailer length")
    view = (f"M32 view={status:02x} zeros={zeros} rows={rows} parents={parents:04x} "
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
        if label in ("dynamic", "dynbad"):
            allocations(tree, label == "dynbad")
        if label in PROFILES:
            mask = profile(tree, label)
        buf = bytearray(tree.read_bytes().ljust(0xef5cb, b"\0"))
        require(len(buf) == 0xef5cb, "tree")
        struct.pack_into(">I", buf, 4, len(buf))
        tree.write_bytes(buf)
        (root/images[1]).write_bytes(rd)
        record = bytearray(Path(images[2]).read_bytes())
        struct.pack_into("<II", record, 112, zlib.crc32(buf), zlib.crc32(rd))
        (root/images[2]).write_bytes(record)
        s = Path("handoff_m32.py").read_text()
        expected = [0x10fff, 0x600, 0xf88]
        if label in ("tree", "both"):
            expected[1] = 0x400
        if label in PROFILES:
            expected[0] = 0x1ffff
        if label.endswith("32"):
            expected[1] = {"offline32": 0x7f7, "nohost32": 0x7fb, "unlink32": 0x77f}.get(label, 0x7ff)
        if label == "narrow32":
            expected[2] = 0xf44
        if label == "badend32":
            expected[0], expected[2] = 0x11fff, 0x788
        s = swap(s, "(0x10fff, 0x600, 0xf88)", repr(tuple(expected)))
        for name in images:
            s = swap(s, digest(Path(name).read_bytes()), digest((root/name).read_bytes()))
        if label in ("dynamic", "dynbad"):
            s = swap(s, "geometry == 0,", "geometry == 0x1000,")
            req = (0x200010001, 0x10001, 0x2000, 0, 0x1800, 0x2000) if label == "dynbad" else (
                0x10001, 0x10001, 0x2000, 1 << 32, 0x1000, 0x2000)
            s = swap(s, "request == (0, 0, 0, 0, 0, 0)", f"request == {req!r}")
            s = swap(s, "(0x63 if valid else 0, 0, 0, 0)", "(0x63, 2 << 32, 0, 0x3000)")
            s = swap(s, "counts=0000000000000000 flags=0000000000000000 free=0 hits=0000000000000000 align=0 largest=0",
                     f"counts={req[0]:016x} flags={req[1]:016x} free=2000 hits={req[3]:016x} align={req[4]:x} largest=2000")
        if label in PROFILES:
            req = (0xc0000, 0x1000b0001, 0, 0xb000b000b000b, 0x400000, 0xa400000)
            s = swap(s, "geometry == 0,", f"geometry == {mask},")
            s = swap(s, "request == (0, 0, 0, 0, 0, 0)", f"request == {req!r}")
            # The independent Linux scan sets the two low bits only for 8-byte
            # values matching the original report. The fixture overrides the
            # tree after the entry stage, retaining the original RD values.
            flags = {"narrow32": 0x60, "badend32": 0x61}.get(label, 0x63)
            s = swap(s, "(0x63 if valid else 0, 0, 0, 0)", f"({flags}, 12 << 32, 0, 423628800)")
            s = swap(s, "counts=0000000000000000 flags=0000000000000000 free=0 hits=0000000000000000 align=0 largest=0",
                     f"counts={req[0]:016x} flags={req[1]:016x} free=0 hits={req[3]:016x} align={req[4]:x} largest=a400000")
        code, nrows, seen, nested, known, arrays, storage, kinds, code2, pair = SURVEY[label].split()
        for before, after in [
            ("M32 sources status=ff rows=0 seen=0000 nested=0000 known=0000 arrays=0000 storage=00 kinds=0000000000000000",
             f"M32 sources status={code} rows={nrows} seen={seen} nested={nested} known={known} arrays={arrays} storage={storage} kinds={kinds}"),
            ("M32 sandbox=ff pair=00000/00000", f"M32 sandbox={code2} pair={pair}"),
            ("M32 view=ff zeros=0 rows=0 parents=0000 children=0 pair=00000/00000", view),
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
