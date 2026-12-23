"""Observe RAM / 05 and all five #M7 checkpoints on one QEMU virt boot."""
# SPDX-License-Identifier: MIT
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time

from marker import (BOOT_SIZE, FAT_START, FAT_END, IMAGE_OFFSET, IMAGE_SIZE,
                    read_checked, require)
from pack import make_disk, verify_disk
from pack_m7 import TRIAL
from verify_handoff import START, CHECKS, start_pc

FB = 0xe3940000
EVENT = FB + 0x1b00000
STRIDE = 3200 * 4
CORNER = FB + 728 * STRIDE + 1120 * 4
CARDS = [
    "1aff0305a8919cc9876acc656765dfb529bf1faedf17580e6aa36b05d8c522f6",
    "42e725a7f78d7c456dba072299e103024b2d2f7cfa6b25552438d1435263b63f",
    "0f75b68c9502ce424c1516e3779b16c9b60718858d926b8a109d34f9836c1955",
    "13334a464af6db897b6d30e1bffd64c39d67f96978952f7f0c4cd0fcd2bba046",
    "833afc7b39cd01b583a48a7e0c7f59e332ce5a3d6029fb26abe084304c4d593c",
]


def execute(vm, op, **args):
    vm.stdin.write(json.dumps({"execute": op, "arguments": args}) + "\n")
    vm.stdin.flush()
    while True:
        reply = json.loads(vm.stdout.readline())
        if "event" not in reply:
            require("return" in reply, str(reply))
            return reply["return"]


def observe(vm, wd, image):
    def snapshot(addr, size, physical=True):
        target = wd / "capture"
        # QMP memsave takes an int64 even for the high half of the VA space.
        if addr >= (1 << 63):
            addr -= 1 << 64
        execute(vm, "pmemsave" if physical else "memsave",
                val=addr, size=size, filename="capture")
        content = target.read_bytes()
        require(len(content) == size, "missing memory")
        return content

    require("QMP" in json.loads(vm.stdout.readline()), "QMP greeting")
    execute(vm, "qmp_capabilities")
    serial, trace = wd / "serial", wd / "trace"
    started = time.monotonic()
    seen = 0
    while vm.poll() is None and time.monotonic() - started < 85:
        time.sleep(0.04)
        if not serial.exists() or b"boot: starting" not in serial.read_bytes():
            continue
        if seen < 5:
            # The bar row is below the numeral. Capture the whole card and
            # the event word together, while guest CPUs are stopped.
            line = snapshot(CORNER + 590 * STRIDE, 960 * 4)
            lit = [line[x*4:x*4+4] == bytes.fromhex("c2e76500")
                   for x in range(204, 780, 120)]
            if lit == [i <= seen for i in range(5)]:
                execute(vm, "stop")
                flag = int.from_bytes(snapshot(EVENT, 4), "little")
                rect = snapshot(CORNER, 680 * STRIDE)
                execute(vm, "cont")
                pixels = b"".join(rect[i:i+3840] for i in range(0, len(rect), STRIDE))
                digest = hashlib.sha256(pixels).hexdigest()
                require(digest == CARDS[seen], f"card {seen+1}: {digest}")
                require(flag == (0x45585337 if seen == 4 else 0), f"event {flag:#x}")
                seen += 1
                print(f"PASS {time.monotonic()-started:.3f}s card {seen} event={flag:#x}", digest)
        if not trace.exists() or not trace.stat().st_size:
            continue
        with trace.open("rb") as f:
            pc = start_pc(f.read(4 << 20), image[START:START+16])
        if pc:
            execute(vm, "stop")
            require(seen == 5, f"reached start_kernel with only {seen} cards")
            require(snapshot(EVENT, 4) == b"7SXE", "exit event missing")
            for name, (offset, n) in CHECKS.items():
                live = snapshot(pc - START + offset, n, physical=False)
                require(live == image[offset:offset+n], name)
                print(name, live.hex() if name == "buildid" else live)
            data = serial.read_bytes()
            for s in (b"muyu: picker 3200x2136 timeout 15", b"muyu: start 0", b"boot: starting"):
                require(data.count(s) == 1, repr(s))
            print("PASS", hex(pc), "start_kernel, #M7, one 15-second picker, five cards")
            return
    raise RuntimeError(f"no start_kernel, {seen} cards observed")


def run(wd):
    boot = read_checked(Path("ram05-m7.img"), BOOT_SIZE, TRIAL)
    image = boot[IMAGE_OFFSET:IMAGE_OFFSET+IMAGE_SIZE]
    menu = read_checked(Path("UniXNU.efi"), 677376,
                        "63988de791211f7ad4b8b0b7c6d712b6ab1a5c71c61761f7aa32c60730a2d39b")
    require(Path("panel.efi").read_bytes().count(menu) == 1, "wrong embedded menu")
    (wd / "data.fat").write_bytes(boot[FAT_START:FAT_END])
    files = {"panel.efi": "BOOT/BOOTAA64.EFI"}
    make_disk(wd / "boot.fat", files, 24 << 20)
    verify_disk(wd / "boot.fat", files)
    command = ["qemu-system-aarch64", "-M", "virt,accel=tcg", "-cpu", "cortex-a72",
               "-m", "3072", "-bios", os.environ["QEMU_EFI"], "-display", "none",
               "-serial", "file:serial", "-monitor", "none", "-qmp", "stdio",
               "-net", "none", "-no-reboot", "-d", "in_asm", "-D", "trace",
               "-dfilter", "0xffff800000000000..0xffffffffffffffff"]
    for name in ("boot", "data"):
        command += ["-drive", f"if=none,id={name},file={name}.fat,format=raw,readonly=on",
                    "-device", "virtio-blk-pci,drive=" + name]
    with subprocess.Popen(command, text=True, cwd=wd, stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE) as vm:
        try:
            observe(vm, wd, image)
        finally:
            if vm.poll() is None:
                vm.terminate()
            vm.wait(timeout=10)
            if (wd / "serial").exists():
                print((wd / "serial").read_bytes()[-2000:])


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        run(Path(tmp))
