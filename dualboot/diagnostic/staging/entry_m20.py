# SPDX-License-Identifier: MIT
"""Exercise the entry on synthetic data only. Halt at the first board instruction."""
from pathlib import Path
import hashlib
import re
import struct
import subprocess
import tempfile
import time

from pack import require, DISK_SIZE, PAGE, MB
from pack_m20 import candidate, checked, TRIAL, SIZE, EMPTY, REPORT, N, FAT
from simulate import BOX, FD, TREE, DISK, IMAGE, SIZE as RD_SIZE, FAT as DST, tree, ramdisk

STOP = bytes.fromhex("00000014")


def trial(wd, data, name, cpu="cortex-a72", dt=BOX, rd=FD, size=RD_SIZE, flags=0,
          cfg=b"BB", cmd="", suffix=b"_b", reserve=0, corrupt=False, refs=(0, 0, 0)):
    alias = name == "alias"
    bad_tree = name == "bad-tree"
    skip = name in ("bad-marker", "busy-marker")
    blob = tree(dt if alias else rd, size, reserve, cmd, "muyu-lab,synthetic")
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
    rec = saved[REPORT:REPORT+192]
    if not skip:
        r = b"YY-" + (b"A" if cmd else b"-") + cfg + bytes([3+16*bool(reserve), size//MB])
        coords = [dt, len(blob), rd, size]
        if alias or bad_tree:
            coords = [0]*4
            r = b"YR----"+bytes([11, size//MB]) if alias else b"H-----\x00\x00"
        expect = EMPTY[:8] + struct.pack("<4Q8s10Q", *coords, r, flags, 0, 0, *refs,
                                         FAT-PAGE+DISK_SIZE, IMAGE, 0, 0x4d3230) + bytes(64)
        require(rec == expect, (name, rec.hex(), expect.hex()))
        disk[REPORT:REPORT+192] = expect
    require(saved == disk, "disk copy")
    if name == "nominal":
        Path("report20.bin").write_bytes(rec)
    print("PASS", name, cpu, hex(regs["PC"]), rec[40:48].hex(), rec[48], hashlib.sha256(rec).hexdigest())


if __name__ == "__main__":
    data = checked(Path("ram04-m20.img").read_bytes(), SIZE, TRIAL)
    args = [Path(name).read_bytes() for name in ("ram04-m19.img", "Entry20.bin", "SILICIUM_UEFI.fd", "Image")]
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
        ("nominal", {}), ("heap", dict(cpu="cortex-a710", dt=0xb2000000, rd=0xb4000000)),
        ("alias", dict(flags=2)), ("bad-tree", dict(flags=2)),
        ("stage-dt", dict(dt=TREE, flags=4)), ("stage-rd", dict(rd=DISK, flags=8)),
        ("oversize", dict(size=30*MB+1, flags=16)), ("reserve", dict(reserve=DISK, refs=(0,0,1))),
        ("bad-sum", dict(corrupt=True, cfg=b"!!", flags=64)),
        ("slot-a", dict(suffix=b"_a", cfg=b"AA", flags=64)),
        ("conflict", dict(cmd="androidboot.slot_suffix=_a", cfg=b"B!", flags=64)),
        ("bad-marker", {}), ("busy-marker", {})
    ]:
        with tempfile.TemporaryDirectory() as temp:
            trial(Path(temp), data, name, **params)
