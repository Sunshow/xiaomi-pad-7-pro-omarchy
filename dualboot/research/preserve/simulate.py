"""QEMU-only preservation experiments. Run in a copy with a synthetic tree and ramdisk."""
# SPDX-License-Identifier: MIT
import hashlib
from pathlib import Path
import re
import struct
import subprocess
import sys
import tempfile
import time

M = 1 << 20
SIZE = 21*M + M//2
BOX, FD, FAT = 0xB00FF000, 0xB0100000, 0xC8000000
TREE, DISK = 0xC6000000, 0xC6200000
STAGE, IMAGE = 0x90000000, 0xA8000000
MARKER = b"MUYU05__PENDING!"


def check(ok, message):
    if not ok:
        raise ValueError(message)


def tree(rd, size, reserve, cmd, tag):
    child = "" if not reserve else f"hole@{reserve:x} {{ reg = <0 0x{reserve:x} 0 0x1000>; }};"
    text = f"""/dts-v1/;
    / {{ compatible = "{tag}"; #address-cells = <2>; #size-cells = <2>;
       chosen {{ bootargs = "{cmd}";
         linux,initrd-start = <0 0x{rd:x}>; linux,initrd-end = <0 0x{rd+size:x}>; }};
       reserved-memory {{ #address-cells = <2>; #size-cells = <2>; ranges; {child} }};
    }};"""
    return subprocess.run(["dtc", "-I", "dts", "-O", "dtb"], check=True,
                          input=text.encode(), stdout=subprocess.PIPE).stdout


def ramdisk(size, suffix, corrupt):
    data = b'androidboot.slot_suffix = "' + suffix + b'"\n'
    tail = data + struct.pack("<II", len(data), sum(data) + corrupt) + b"#BOOTCONFIG\n" + bytes(3)
    return (bytes(range(256)) * (size//256 + 1))[:size-len(tail)] + tail


def trial(base, label, result, *, fdt=0xB2000000, rd=0xB4000000, size=SIZE,
          reserve=0, corrupt=False, cmd="", suffix=b"_b", tag="muyu-lab,synthetic", alias=False):
    with tempfile.TemporaryDirectory(dir="/tmp") as d:
        wd = Path(d)
        blob = tree(fdt if alias else rd, size, reserve, cmd, tag)
        disk = ramdisk(size, suffix, corrupt)
        check(fdt + len(blob) <= rd or rd + size <= fdt, "fixture overlaps")
        (wd / "tree").write_bytes(blob)
        (wd / "ramdisk").write_bytes(disk)
        entry = IMAGE if result == "control" else STAGE
        (wd / "call").write_bytes(struct.pack("<4IQQ", 0x58000080, 0x580000a1,
                                           0xd61f0020, 0xd503201f, fdt, entry))
        cmdline = ["qemu-system-aarch64", "-M", "virt,accel=tcg", "-m", "3072", "-cpu", "cortex-a72",
                   "-display", "none", "-net", "none", "-serial", "none", "-monitor", "stdio"]
        for file, at in ((base / "image", IMAGE), (base / "fixture.bin", STAGE), ("tree", fdt), ("ramdisk", rd)):
            cmdline.extend(["-device", f"loader,file={file},addr={at:#x},force-raw=on"])
        cmdline.extend(["-device", "loader,file=call,addr=0x90100000,force-raw=on,cpu-num=0"])
        rejected = result == "reject"
        ops = ["stop", "info registers", f"pmemsave {BOX:#x} 24 mailbox"]
        if not rejected:
            new_fdt, new_rd = (fdt, rd) if result == "control" else (TREE, DISK)
            ops += [f"pmemsave {new_fdt:#x} {len(blob)} saved.tree",
                    f"pmemsave {new_rd:#x} {size} saved.ramdisk"]
            if m19:
                ops.append(f"pmemsave {FAT:#x} {len(fat)} copied.fat")
            else:
                ops.append(f"pmemsave {FAT + base_offset:#x} 16 report")
        with subprocess.Popen(cmdline, cwd=wd, text=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as vm:
            try:
                time.sleep(1.6)
                log = vm.communicate("\n".join(ops + ["quit", ""]), timeout=20)[0]
            finally:
                if vm.poll() is None:
                    vm.kill()
        regs = re.search(r"PC=([0-9a-f]+)\s+X0?0=([0-9a-f]+)", log)
        check(regs and vm.returncode == 0, label)
        pc, x0 = [int(v, 16) for v in regs.groups()]
        box = (wd / "mailbox").read_bytes()
        if rejected:
            check(pc == STAGE + 0x18 and not x0 and not any(box), (label, hex(pc), hex(x0)))
        else:
            check(pc == FD and x0 == new_fdt, (label, hex(pc), hex(x0)))
            check(box == struct.pack("<8sQQ", b"UNXNRDK1", FAT, 0x3cd0000), "mailbox")
            if m19:
                check((wd / "copied.fat").read_bytes() == fat, "FAT changed")
            else:
                report = (wd / "report").read_bytes()
                check(report == b"MUYU05__YY--BB" + bytes([3, size//M]), report)
            saved_tree = (wd / "saved.tree").read_bytes()
            saved_disk = (wd / "saved.ramdisk").read_bytes()
            if result == "control":
                check(saved_tree != blob and saved_disk != disk, "control did not overwrite both inputs")
            else:
                check(saved_tree == tree(DISK, size, reserve, cmd, tag), "DTB or initrd pointers")
                check(saved_disk == disk, "ramdisk or bootconfig changed")
                if m19 and fdt == BOX and rd == FD:
                    # Only export the checked synthetic pair for the separate
                    # generic EFI simulation. Never emit an Android image.
                    with Path("synthetic.dtb").open("xb") as f:
                        f.write(saved_tree)
                    with Path("synthetic.initrd").open("xb") as f:
                        f.write(saved_disk)
        print("PASS", label, result, hex(pc), hex(x0))


if __name__ == "__main__":
    check(sys.argv[1:] in ([], ["--m19"]), "usage: simulate.py [--m19]")
    m19 = bool(sys.argv[1:])
    # Halt before the first instruction of either board-specific FD.
    source = Path("../ram04-m19.img" if m19 else "../reference.img").read_bytes()
    expected = ("d7b3cb8957e23e244901bacbb190987e769e91e1770c59eba82a32775f7d4948" if m19 else
                "a95bf2dcd01ec0462ea6a797147b226b3ee16cb54ecae59c60594f286d05de00")
    check(hashlib.sha256(source).hexdigest() == expected, "reference")
    if m19:
        check(hashlib.sha256(Path("fixture.bin").read_bytes()).hexdigest() ==
              "3da52d7c08a4a4c6cede06f9138f36d6b0d28dde86dc26f8edeeca86cde36623", "fixture")
    stub = 25280
    payload = source[4096:]
    fat = payload[stub+3*M:stub+3*M+0x3cd0000]
    if m19:
        check(hashlib.sha256(fat).hexdigest() ==
              "bf8d6c22bfcf226ad08ae28402770c17f426e839469428ffe25ce874126a02b9", "M19 FAT")
    else:
        check(fat.count(MARKER) == 1, "report offset")
        base_offset = fat.index(MARKER)
    with tempfile.TemporaryDirectory(dir="/tmp") as path:
        base = Path(path)
        (base / "fixture.bin").write_bytes(Path("fixture.bin").read_bytes())
        (base / "image").write_bytes(payload[:stub] + bytes.fromhex("00000014") + payload[stub+4:])
        trial(base, "unprotected mailbox + firmware", "control", fdt=BOX, rd=FD)
        trial(base, "mailbox + firmware", "preserved", fdt=BOX, rd=FD)
        trial(base, "firmware + FAT", "preserved", fdt=FD, rd=FAT)
        trial(base, "FAT + firmware", "preserved", fdt=FAT+4096, rd=FD)
        trial(base, "heap + heap", "preserved")
        trial(base, "maximum ramdisk", "preserved", size=30*M)
        trial(base, "one byte over", "reject", size=30*M+1)
        trial(base, "tree inside staging area", "reject", fdt=TREE)
        trial(base, "initrd crossing staging boundary", "reject", rd=TREE-4096)
        trial(base, "source alias", "reject", alias=True)
        trial(base, "reserved area", "reject", reserve=DISK)
        trial(base, "trailer sum", "reject", corrupt=True)
        trial(base, "unexpected source slot", "reject", suffix=b"_a")
        trial(base, "other suffix present", "reject", cmd="androidboot.slot_suffix=_a")
        trial(base, "unknown tree", "reject", tag="other,fixture")
