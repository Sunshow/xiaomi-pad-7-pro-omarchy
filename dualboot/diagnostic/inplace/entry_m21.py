# SPDX-License-Identifier: MIT
"""Exercise the entry on synthetic data only. Halt at the first board instruction."""
from pathlib import Path
import hashlib
import re
import struct
import subprocess
import tempfile
import time
import zlib

from pack import require, DISK_SIZE, PAGE, MB
from pack_m21 import candidate, checked, TRIAL, SIZE, EMPTY, REPORT, N, FAT
from simulate import BOX, FD, IMAGE, FAT as DST, tree, ramdisk

STOP = bytes.fromhex("00000014")


def trial(wd, data, name, cpu="cortex-a72", dt=0xb68b0000, rd=0xb6ab1000, size=0x154d844, flags=0,
          cfg=b"BB", cmd="", suffix=b"_b", reserve=0, corrupt=False, refs=(0, 0, 0)):
    alias = name == "alias"
    bad_tree = name == "bad-tree"
    skip = name in ("bad-marker", "busy-marker")
    blob = tree(dt if alias else rd, size, reserve, cmd, "muyu-lab,synthetic")
    if name == "classes":
        text = """/dts-v1/;
        / { compatible = "muyu-lab,synthetic"; #address-cells = <2>; #size-cells = <2>;
        chosen { linux,initrd-start = <0 0xb6ab1000>; linux,initrd-end = <0 0xb7ffe844>;
                 sample = <0xb6ab1000>; };
        reserved-memory { #address-cells = <2>; #size-cells = <2>; ranges; };
        demo@b6ab1000 { reg = <0 0xb6ab1000 0 0x1000>; qcom,mdss-dsi-on-command = <0xb6ab1000>;
                         sample = <0xb6ab1000>; mi,mdss-dsi-test-command = <0xc6000010>; }; };"""
        blob = subprocess.run(["dtc", "-I", "dts", "-O", "dtb"], input=text.encode(),
                              check=True, stdout=subprocess.PIPE).stdout
    blob = (blob[:4] + struct.pack(">I", 0xef5cb) + blob[8:]).ljust(0xef5cb, b"\0")
    if bad_tree:
        blob = b"BAD!" + blob[4:]
    rddata = ramdisk(size, suffix, corrupt)
    image = bytearray(data[PAGE:])
    image[N:N+4] = STOP
    if skip:
        image[FAT-PAGE+REPORT+(0 if name == "bad-marker" else 184)] ^= 1
    (wd/"image").write_bytes(image)
    (wd/"call").write_bytes(struct.pack("<4IQQ", 0x58000080, 0x580000a1,
                                       0xd61f0020, 0xd503201f, dt, IMAGE))
    args = ["qemu-system-aarch64", "-M", "virt,accel=tcg", "-m", "3072", "-cpu", cpu,
            "-display", "none", "-net", "none", "-serial", "none", "-monitor", "stdio",
            "-device", f"loader,file=image,addr={IMAGE:#x},force-raw=on",
            "-device", "loader,file=call,addr=0x90000000,force-raw=on,cpu-num=0"]
    ops = ["stop", "info registers", f"pmemsave {BOX:#x} 24 box",
           f"pmemsave {FD:#x} {3*MB} fd", f"pmemsave {DST:#x} {DISK_SIZE} disk",
           f"pmemsave {IMAGE+FAT-PAGE+REPORT:#x} 192 source"]
    for path, addr, content in [("dt", dt, blob), ("rd", rd, rddata),
                                ("lo", DST-PAGE, b"Y"*PAGE), ("hi", DST+DISK_SIZE, b"Z"*PAGE)]:
        (wd/path).write_bytes(content)
        args.extend(["-device", f"loader,file={path},addr={addr:#x},force-raw=on"])
        if path in ("lo", "hi"):
            ops.append(f"pmemsave {addr:#x} {PAGE} saved-{path}")
    ops += [f"pmemsave {dt:#x} {len(blob)} saved-dt", f"pmemsave {rd:#x} {size} saved-rd"]
    with subprocess.Popen(args, cwd=wd, text=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as vm:
        try:
            time.sleep(1.7)
            log = vm.communicate("\n".join(ops+["quit", ""]), timeout=20)[0]
        finally:
            if vm.poll() is None:
                vm.kill()
    regs = {k: int(v, 16) for k, v in re.findall(r"(PC|X[0-9]{2})=([a-fA-F0-9]+)", log)}
    require(vm.returncode == 0 and regs["PC"] == FD and regs["X00"] == dt, "board entry")
    for path in ("lo", "hi"):
        require((wd/path).read_bytes() == (wd/("saved-"+path)).read_bytes(), path)
    require((wd/"box").read_bytes() == struct.pack("<8sQQ", b"UNXNRDK1", DST, DISK_SIZE), "mailbox")
    require((wd/"fd").read_bytes() == image[N:FAT-PAGE], "FD copy")
    disk = image[FAT-PAGE:FAT-PAGE+DISK_SIZE]
    saved = (wd/"disk").read_bytes()
    require((wd/"source").read_bytes() == disk[REPORT:REPORT+192], "source modified")
    require((wd/"saved-dt").read_bytes() == blob and (wd/"saved-rd").read_bytes() == rddata,
            "original data changed at entry")
    rec = saved[REPORT:REPORT+192]
    if not skip:
        r = b"YY-" + (b"A" if cmd else b"-") + cfg + bytes([3+16*bool(reserve), size//MB])
        coords = [dt, len(blob), rd, size]
        if alias or bad_tree:
            coords = [0]*4
            r = b"YR----"+bytes([11, size//MB]) if alias else b"H-----\x00\x00"
        sums = (zlib.crc32(blob) | (zlib.crc32(rddata) << 32)) if not flags else 0
        marker = 0x4d3231 if not flags else 0x4d3200
        expect = EMPTY[:8] + struct.pack("<4Q8s10Q", *coords, r, flags, 0, 0, *refs,
                                         FAT-PAGE+DISK_SIZE, IMAGE, sums, marker) + bytes(64)
        require(rec == expect, (name, rec.hex(), expect.hex()))
        disk[REPORT:REPORT+192] = expect
    require(saved == disk, "disk copy")
    if name == "nominal":
        Path("report21.bin").write_bytes(rec)
        Path("synthetic-tree").write_bytes(blob)
        Path("synthetic-ramdisk").write_bytes(rddata)
    print("PASS", name, cpu, hex(regs["PC"]), rec[40:48].hex(), rec[48], hashlib.sha256(rec).hexdigest())


if __name__ == "__main__":
    data = checked(Path("ram04-m21.img").read_bytes(), SIZE, TRIAL)
    args = [Path(name).read_bytes() for name in ("ram04-m20.img", "Entry21.bin", "SILICIUM_UEFI.fd", "Image")]
    require(candidate(*args) == data, "package")
    for i in range(4):
        mutated = args.copy()
        mutated[i] = mutated[i][:-1]
        try:
            candidate(*mutated)
        except ValueError:
            continue
        raise ValueError("damaged input accepted")
    print("PASS 4 damaged package inputs rejected")
    for name, params in [
        ("nominal", {}), ("a710", dict(cpu="cortex-a710")),
        ("classes", dict(refs=(0, 0x1000100010001, 0x10000))),
        ("alias", dict(flags=258)), ("bad-tree", dict(flags=258)),
        ("outside-dt", dict(dt=0xb5000000, flags=256)),
        ("outside-rd", dict(rd=0xb8000000, flags=256)),
        ("over-by-one", dict(size=0xb8000001-0xb6ab1000, flags=256)),
        ("boundary", dict(size=0xb8000000-0xb6ab1000)),
        ("oversize", dict(size=30*MB+1, flags=272)),
        ("reserved", dict(reserve=0xb6000000, flags=256)),
        ("bad-sum", dict(corrupt=True, cfg=b"!!", flags=320)),
        ("slot-a", dict(suffix=b"_a", cfg=b"AA", flags=320)),
        ("conflict", dict(cmd="androidboot.slot_suffix=_a", cfg=b"B!", flags=320)),
        ("bad-marker", {}), ("busy-marker", {})
    ]:
        with tempfile.TemporaryDirectory() as temp:
            trial(Path(temp), data, name, **params)
