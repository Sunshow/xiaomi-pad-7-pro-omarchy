"""Exercise the native #M8 probes in one QEMU boot with the virtual panel."""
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
from pack_m8 import TRIAL
from panel_boot import execute, CORNER, STRIDE, EVENT
from verify_handoff import START, CHECKS, start_pc


def reference(step):
    glyph = [
        (31, 16, 16, 30, 1, 1, 30),
        (14, 16, 16, 30, 17, 17, 14),
        (31, 1, 2, 4, 8, 8, 8),
        (14, 17, 17, 14, 17, 17, 14),
        (14, 17, 17, 15, 1, 1, 14),
    ][step-5]
    pixels = bytearray(bytes.fromhex("23191000") * (960*680))

    def box(x, y, width, height, color):
        line = bytes.fromhex(color) * width
        for r in range(y, y + height):
            j = (r * 960 + x) * 4
            pixels[j:j+len(line)] = line

    for row, bits in enumerate(glyph):
        for col in range(5):
            if bits & (16 >> col):
                box(320+64*col, 72+64*row, 64, 64, "fff8f400")
    for i in range(5):
        box(188+120*i, 576, 104, 24, "6cb3ff00" if i <= step-5 else "55463400")
    return pixels


def observe(vm, wd, image):
    def snapshot(addr, size, physical=True):
        target = wd / "capture"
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
            lit = [line[x*4:x*4+4] == bytes.fromhex("6cb3ff00")
                   for x in range(204, 780, 120)]
            if lit == [i <= seen for i in range(5)]:
                execute(vm, "stop")
                flag = int.from_bytes(snapshot(EVENT, 4), "little")
                rect = snapshot(CORNER, 680 * STRIDE)
                execute(vm, "cont")
                pixels = b"".join(rect[i:i+3840] for i in range(0, len(rect), STRIDE))
                digest = hashlib.sha256(pixels).hexdigest()
                require(pixels == reference(seen + 5), f"card {seen+5}: {digest}")
                require(flag == 0x45585337, f"event {flag:#x}")
                seen += 1
                print(f"PASS {time.monotonic()-started:.3f}s card {seen+4} event={flag:#x}", digest)
        if not trace.exists() or not trace.stat().st_size:
            continue
        with trace.open("rb") as f:
            pc = start_pc(f.read(4 << 20), image[START:START+16])
        if pc and seen == 5:
            execute(vm, "stop")
            require(snapshot(pc - START + 0x1d59370, 4, physical=False) == b"1_8M", "native ticket")
            require(snapshot(EVENT, 4) == b"7SXE", "exit event missing")
            for name, (offset, n) in CHECKS.items():
                live = snapshot(pc - START + offset, n, physical=False)
                require(live == image[offset:offset+n], name)
                print(name, live.hex() if name == "buildid" else live)
            data = serial.read_bytes()
            for s in (b"muyu: picker 3200x2136 timeout 15", b"muyu: start 0", b"boot: starting"):
                require(data.count(s) == 1, repr(s))
            print("PASS", hex(pc), "start_kernel, #M8, one 15-second picker, five cards")
            return
    raise RuntimeError(f"incomplete boot: {seen} cards observed")


def run(wd):
    boot = read_checked(Path("ram05-m8.img"), BOOT_SIZE, TRIAL)
    image = boot[IMAGE_OFFSET:IMAGE_OFFSET+IMAGE_SIZE]
    menu = read_checked(Path("UniXNU.efi"), 677376,
                        "63988de791211f7ad4b8b0b7c6d712b6ab1a5c71c61761f7aa32c60730a2d39b")
    require(Path("panel.efi").read_bytes().count(menu) == 1, "wrong embedded menu")
    (wd / "data.fat").write_bytes(boot[FAT_START:FAT_END])
    files = {"panel.efi": "BOOT/BOOTAA64.EFI"}
    make_disk(wd / "boot.fat", files, 24 << 20)
    verify_disk(wd / "boot.fat", files)
    command = ["qemu-system-aarch64", "-M", "virt,accel=tcg,acpi=on", "-cpu", "cortex-a72",
               # The unmodified embedded DTB allocates page tables from the
               # top of RAM at 40 GiB. Back that range without 40 GiB of RAM.
               "-m", "size=3072M,slots=1,maxmem=40G",
               "-object", "memory-backend-ram,id=top,size=256M,prealloc=off",
               "-device", "pc-dimm,memdev=top,addr=0x9f0000000",
               "-bios", os.environ["QEMU_EFI"], "-display", "none",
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
