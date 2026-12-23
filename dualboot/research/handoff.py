"""QEMU-only collision tests at the first instruction of RAM / 04 firmware."""
# SPDX-License-Identifier: MIT
from pathlib import Path
import re
import struct
import subprocess
import sys
import tempfile
import time

from pack import digest, require, DISK_SIZE, MB

SOURCE = 0xa8000000
FD = 0xb0100000
BOX = 0xb00ff000
FAT = 0xc8000000
WRITES = [(BOX, 24), (FD, 3 * MB), (FAT, DISK_SIZE)]
INITRD_SIZE = 22 * MB
REFERENCE = "a4c92595807f9dc6c080f0ad3fd8be1e374550d2865d74086e3ffced8d572197"


def intersects(x, size, y, span):
    return x < y + span and y < x + size


def trial(base, fdt, rd, expected):
    with tempfile.TemporaryDirectory() as tmp:
        wd = Path(tmp)
        # Supply x0 to the unmodified shim. No real ABL or board MMIO.
        # ldr x0, +16 ; ldr x1, +20 ; br x1 ; nop ; x0 ; target
        (wd / "caller").write_bytes(struct.pack("<4IQQ", 0x58000080, 0x580000a1,
                                                0xd61f0020, 0xd503201f, fdt, SOURCE))
        tree = f"""/dts-v1/;
        / {{ compatible = "test,fixture"; chosen {{
          linux,initrd-start = <0 0x{rd:x}>;
          linux,initrd-end = <0 0x{rd + INITRD_SIZE:x}>;
        }}; }};"""
        dtb = subprocess.run(["dtc", "-I", "dts", "-O", "dtb"], input=tree.encode(),
                             check=True, stdout=subprocess.PIPE).stdout
        (wd / "tree").write_bytes(dtb)
        buffers = [("tree", fdt, len(dtb)), ("initrd", rd, INITRD_SIZE)]
        require(not intersects(fdt, len(dtb), rd, INITRD_SIZE), "fixture collision")
        for _, addr, n in buffers:
            require(not intersects(addr, n, SOURCE, (base/"ram04").stat().st_size), "input collision")
        predicted = [name for name, addr, n in buffers
                     if any(intersects(addr, n, dst, size) for dst, size in WRITES)]
        require(predicted == expected, "bad test")
        cmd = ["qemu-system-aarch64", "-M", "virt,accel=tcg", "-m", "3072", "-cpu", "cortex-a72",
               "-display", "none", "-net", "none", "-serial", "none", "-monitor", "stdio",
               "-device", f"loader,file={base}/ram04,addr={SOURCE:#x},force-raw=on",
               "-device", f"loader,file=tree,addr={fdt:#x},force-raw=on",
               "-device", f"loader,file={base}/initrd,addr={rd:#x},force-raw=on",
               "-device", "loader,file=caller,addr=0x90000000,force-raw=on,cpu-num=0"]
        commands = ["stop", "info registers"]
        commands.extend(f"pmemsave {a:#x} {n} {name}.out" for name, a, n in buffers)
        with subprocess.Popen(cmd, cwd=wd, text=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as vm:
            try:
                time.sleep(1.5)
                log = vm.communicate("\n".join(commands + ["quit", ""]), timeout=18)[0]
            finally:
                if vm.poll() is None:
                    vm.kill()
        registers = [line for line in log.splitlines() if "PC=" in line or " X0" in line]
        print("registers", registers[:2])
        require(vm.returncode == 0 and f"PC={FD:016x}" in log and
                re.search(rf"X0?0\s*={fdt:016x}", log), str(registers[:2]))
        changed = []
        for name, _, n in buffers:
            out = wd / (name + ".out")
            require(out.stat().st_size == n, "short read")
            if digest(out) != digest((base if name == "initrd" else wd) / name):
                changed.append(name)
        require(changed == expected, str(changed))
        print(f"PASS x0={fdt:#x} preserved, initrd={rd:#x}, changed buffers={changed}")


def main(img):
    require(digest(img) == REFERENCE, "RAM / 04 only")
    data = bytearray(img.read_bytes()[4096:])
    offset = 320
    require(data[offset+40:offset+44] == b"_FVH", "FD placement")
    # Replace the FD entry with b . to stop before firmware-specific hardware access.
    data[offset:offset+4] = bytes.fromhex("00000014")
    with tempfile.TemporaryDirectory() as d:
        base = Path(d)
        (base / "ram04").write_bytes(data)
        (base / "initrd").write_bytes(bytes([0x5a]) * INITRD_SIZE)
        print("synthetic initrd SHA-256", digest(base / "initrd"))
        trial(base, 0xae000000, 0xac000000, [])
        trial(base, BOX, 0xac000000, ["tree"])
        trial(base, 0xae000000, FD, ["initrd"])
        trial(base, FAT + 4096, 0xac000000, ["tree"])


if __name__ == "__main__":
    main(Path(sys.argv[1]))
