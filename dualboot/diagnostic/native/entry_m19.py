# SPDX-License-Identifier: MIT
"""Run the real #M19 copy loop and check both sides of its reserved range."""
from pathlib import Path
import re
import struct
import subprocess
import tempfile
import time

from pack import DISK_SIZE, MB, PAGE, require
from pack_m19 import FAT, N, TRIAL, SIZE, candidate, checked

DST, BOX, FW = 0xc8000000, 0xb00ff000, 0xb0100000
STOP = bytes.fromhex("00000014")
COPY = 0xec


def trial(wd, raw, cpu, before):
    # Stop at the first LDP, or halt the FD immediately on entry. Never
    # execute machine-specific firmware in this virtual machine.
    pc = COPY if before else N
    src = 0xa8000000
    dt = 0xae000000
    (wd / "image").write_bytes(raw[:pc] + STOP + raw[pc+4:])
    (wd / "call").write_bytes(struct.pack("<4IQQ", 0x58000080, 0x580000a1,
                                        0xd61f0020, 0xd503201f, dt, src))
    cmd = ["qemu-system-aarch64", "-M", "virt,accel=tcg", "-m", "3072", "-cpu", cpu,
           "-display", "none", "-net", "none", "-serial", "none", "-monitor", "stdio",
           "-device", f"loader,file=image,addr={src:#x},force-raw=on",
           "-device", "loader,file=call,addr=0x90000000,force-raw=on,cpu-num=0"]
    ops = ["stop", "info registers", f"pmemsave {BOX:#x} 24 box"]
    for name, addr, val in [("left", DST-PAGE, 0x63), ("right", DST+DISK_SIZE, 0x27),
                            ("prior", DST+0x420140, 0xa5)]:
        (wd / name).write_bytes(bytes([val]) * PAGE)
        cmd.extend(["-device", f"loader,file={name},addr={addr:#x},force-raw=on"])
        ops.append(f"pmemsave {addr:#x} {PAGE} saved-{name}")
    if not before:
        ops += [f"pmemsave {FW:#x} {3*MB} fd", f"pmemsave {DST:#x} {DISK_SIZE} disk"]
    with subprocess.Popen(cmd, text=True, cwd=wd, stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE) as vm:
        try:
            time.sleep(1.6)
            log = vm.communicate("\n".join(ops + ["quit", ""]), timeout=18)[0]
        finally:
            if vm.poll() is None:
                vm.kill()
    regs = {k: int(v, 16) for k, v in re.findall(r"(PC|X[0-9]{2})=([a-fA-F0-9]+)", log)}
    require(vm.returncode == 0 and regs["X00"] == dt, "x0")
    for name in ("left", "right"):
        require((wd / name).read_bytes() == (wd / ("saved-" + name)).read_bytes(), name)
    box = (wd / "box").read_bytes()
    if before:
        require(not any(box) and (wd / "prior").read_bytes() == (wd / "saved-prior").read_bytes(),
                "premature overwrite")
        for name, expected in [("PC", src+COPY), ("X04", src+FAT-PAGE), ("X06", 64),
                               ("X07", DST+DISK_SIZE), ("X08", DST+DISK_SIZE), ("X09", DST),
                               ("X10", DST), ("X11", DISK_SIZE), ("X30", src+0xb0)]:
            require(regs[name] == expected, name)
    else:
        require(regs["PC"] == FW and box == struct.pack("<8sQQ", b"UNXNRDK1", DST, DISK_SIZE),
                "firmware entry and mailbox")
        require((wd / "fd").read_bytes() == STOP + raw[N+4:FAT-PAGE], "firmware copy")
        require((wd / "disk").read_bytes() == raw[FAT-PAGE:FAT-PAGE+DISK_SIZE], "disk copy")
    print("PASS", cpu, "before copy" if before else "complete FD and disk", hex(regs["PC"]),
          "both 4 KiB guards intact")


def main():
    boot = checked(Path("ram04-m19.img").read_bytes(), SIZE, TRIAL)
    base = Path("ram04.img").read_bytes()
    stub = Path("MuyuBoot.bin").read_bytes()
    image = Path("Image").read_bytes()
    require(candidate(base, stub, image) == boot, "pack")
    for bad in [(base[:-1], stub, image), (base, stub[:-1], image), (base, stub, image[:-1]),
                (base, stub[:0x148]+bytes(4)+stub[0x14c:], image), (base, stub, Path("production").read_bytes())]:
        try:
            candidate(*bad)
        except ValueError:
            continue
        raise RuntimeError("invalid input accepted")
    print("PASS 5 invalid inputs rejected")
    require(stub[COPY:COPY+4] == bytes.fromhex("8518c1a8") and
            stub[0x148:0x14c] == bytes.fromhex("277e0bd5"), "copy and dc civac")
    for field in range(15):
        step = 4 << field
        require(DST % step == DISK_SIZE % step == 0, "partial cache line")
    for cpu in ("cortex-a72", "cortex-a710"):
        for before in (True, False):
            with tempfile.TemporaryDirectory() as wd:
                trial(Path(wd), boot[PAGE:], cpu, before)


if __name__ == "__main__":
    main()
