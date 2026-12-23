"""Run the shipped ARM64 shim with the real FAT and a halted FD entry in QEMU."""
import re
import struct
import subprocess
import tempfile
import time
from pathlib import Path
from pack import require, MB

FD = 0xb0100000
FAT = 0xc8000000
BOX = 0xb00ff000
N = len(Path("MuyuBoot.bin").read_bytes())


def simulate(directory, source, bad_magic=False):
    raw = Path("muyu-menu-ram.img").read_bytes()[4096:]
    size, = struct.unpack_from("<Q", raw, 16)
    payload = raw[N + 3 * MB:size]
    # Only change the entry instruction of the virtual firmware to "b .".
    # Do not execute device-specific MMIO in the VM.
    halted = raw[:N] + bytes.fromhex("00000014") + raw[N + 4:]
    if bad_magic:
        off = N + 3 * MB + 510
        halted = halted[:off] + b"!" + halted[off + 1:]
    (directory / "image").write_bytes(halted)
    valid = source < 0xb0000000 and not bad_magic
    commands = ["stop", "info registers", f"pmemsave {BOX:#x} 24 mailbox"]
    if valid:
        commands += [f"pmemsave {FD:#x} {3*MB} fd", f"pmemsave {FAT:#x} {len(payload)} disk"]
    cmd = ["qemu-system-aarch64", "-M", "virt,accel=tcg", "-m", "3072", "-cpu", "cortex-a72",
           "-display", "none", "-net", "none", "-serial", "none", "-monitor", "stdio",
           "-device", f"loader,file=image,addr={source:#x},force-raw=on,cpu-num=0"]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          cwd=directory, text=True) as vm:
        try:
            time.sleep(1.5)
            log = vm.communicate("\n".join(commands + ["quit", ""]), timeout=12)[0]
        finally:
            if vm.poll() is None:
                vm.kill()
    pc = re.search(r"PC=([0-9a-fA-F]{16})", log)
    require(pc, log[-850:])
    pos = int(pc[1], 16)
    box = (directory / "mailbox").read_bytes()
    if valid:
        require(pos == FD, "handoff at " + hex(pos))
        require(box == struct.pack("<8sQQ", b"UNXNRDK1", FAT, len(payload)), box.hex())
        require((directory / "fd").read_bytes() == halted[N:N + 3 * MB], "FD copy")
        require((directory / "disk").read_bytes() == payload, "FAT copy")
    else:
        require(source <= pos < source + N and not any(box), "guard did not stop")
    print(f"PASS stub source={source:#x} bad_magic={bad_magic} pc={pos:#x} box={box.hex()}")


for base, corrupt in [(0xa8000000, False), (0xb4000000, False), (0xa8000000, True)]:
    with tempfile.TemporaryDirectory() as d:
        simulate(Path(d), base, corrupt)
