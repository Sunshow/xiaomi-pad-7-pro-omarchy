"""Cross-check two synthetic QEMU failures against the #M9 EFI console."""
# SPDX-License-Identifier: MIT
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time

from PIL import Image

from marker import (BOOT_SIZE, FAT_START, FAT_END, IMAGE_OFFSET, IMAGE_SIZE,
                    read_checked, require)
from pack import make_disk, verify_disk
from pack_m9 import TRIAL
from panel_boot import execute, FB, STRIDE, EVENT
from verify_handoff import START, start_pc


# Offsets apply only to the exact #M9 Image and System.map.
MARKERS = {"banner": (0x1738e2d, 52), "uts": (0x3c15f03, 52), "buildid": (0x1c73cbc, 20)}
PAGING_RETURN = 0x1c84274
PSCI_DT_INIT = 0x1cd380c
RESTART = 0x18e30
LOG_BUF = 0x3c88128
SYSTEM_STATE = 0x39f9c00
LAST = "Reboot failed -- System halted"


def decode(panel, kernel):
    # Read the exact 16x32 glyphs embedded in this Image.
    font = kernel[0x13532e8:0x13532e8+16384]
    table = {font[i*64:(i+1)*64]: chr(i) for i in range(32, 127)}
    monochrome = panel.convert("L").point(lambda x: 255 if x == 255 else 0, mode="1")
    lines = []
    for y in range(0, panel.height-31, 32):
        row = "".join(table.get(monochrome.crop((x, y, x+16, y+32)).tobytes(), "?")
                      for x in range(0, panel.width-15, 16))
        lines.append(row.rstrip())
    return "\n".join(lines)


def observe(vm, wd, image, high, out):
    def snapshot(addr, size, physical=False):
        if addr >= (1 << 63):
            addr -= 1 << 64
        execute(vm, "pmemsave" if physical else "memsave",
                val=addr, size=size, filename="capture")
        data = (wd / "capture").read_bytes()
        require(len(data) == size, "size")
        return data

    def pixels(first, height):
        data = snapshot(FB + STRIDE*first, STRIDE*height, True)
        return Image.frombytes("RGB", (3200, height), data, "raw", "BGRX")

    require("QMP" in json.loads(vm.stdout.readline()), "QMP greeting")
    execute(vm, "qmp_capabilities")
    started = time.monotonic()
    targets = (("Oops - Undefined instruction", "psci_dt_init+") if high else
               ("synchronous external abort", "paging_init+"))
    targets += ("Kernel panic", "Rebooting in 20 seconds")
    # system_state = SYSTEM_RESTART triggers WARN_ON in __early_ioremap
    # during failed restart output. Save evidence before the ring rolls over.
    evidence = {}
    trace, log = wd / "trace", wd / "serial"
    base = None
    while vm.poll() is None and time.monotonic() - started < 90:
        time.sleep(0.05)
        if not log.exists() or b"boot: starting" not in log.read_bytes():
            continue
        if base is None:
            with trace.open("rb") as f:
                pc = start_pc(f.read(4 << 20), image[START:START+16])
            if not pc:
                continue
            print("start_kernel", hex(pc))
            base = pc - START
        messages = snapshot(base + LOG_BUF, 1 << 17)
        for target in targets:
            if target not in evidence and target.encode() in messages:
                evidence[target] = messages
                print(f"{time.monotonic()-started:.2f}s guest printk", target)
        if len(evidence) == len(targets) and LAST in decode(pixels(64*32, 64), image):
            break
    require(base is not None, "no kernel trace")
    execute(vm, "stop")
    require(snapshot(EVENT, 4, True) == b"7SXE", "no exit event")
    require(b"picker 3200x2136 timeout 15" in log.read_bytes(), "menu")
    for label, (off, size) in MARKERS.items():
        data = snapshot(base + off, size)
        require(data == image[off:off+size], label)
        print(label, data.hex() if label == "buildid" else data)
    panel = pixels(0, 2136)
    panel.save(out / "qemu-earlycon.png")
    text = decode(panel, image)
    (out / "qemu-earlycon.txt").write_text(text)
    print("panel RGB SHA-256", hashlib.sha256(panel.tobytes()).hexdigest())
    blocks = trace.read_bytes()
    for label, off, expected in (("paging_init return", PAGING_RETURN, high),
                                 ("psci_dt_init", PSCI_DT_INIT, high),
                                 ("machine_restart", RESTART, True)):
        present = f"{base + off:#x}:".encode() in blocks
        print("QEMU trace", label, present)
        require(present == expected, label)
    for i, target in enumerate(targets):
        require(target in text and target in evidence, target)
        (out / f"printk-{i}.bin").write_bytes(evidence[target])
        print("PASS guest printk and decoded framebuffer", target)
    # This checks for the printed line, not completion of the final printk
    # or success of the guest's deliberately unsupported restart request.
    state = int.from_bytes(snapshot(base + SYSTEM_STATE, 4), "little")
    require(state == 6 and LAST.encode() in image and LAST in text, "restart output")
    print("PASS #M9", out, "SYSTEM_RESTART", state, LAST)


def run(wd, high, out):
    boot = read_checked(Path("ram05-m9.img"), BOOT_SIZE, TRIAL)
    image = boot[IMAGE_OFFSET:IMAGE_OFFSET+IMAGE_SIZE]
    menu = read_checked(Path("UniXNU.efi"), 677376,
                        "63988de791211f7ad4b8b0b7c6d712b6ab1a5c71c61761f7aa32c60730a2d39b")
    read_checked(Path("panel.efi"), 680960,
                 "5935d747a04435332d02d93afb8627c97ec260be94eae62a86b545621af92502")
    require(Path("panel.efi").read_bytes().count(menu) == 1, "wrong embedded menu")
    (wd / "data.fat").write_bytes(boot[FAT_START:FAT_END])
    files = {"panel.efi": "BOOT/BOOTAA64.EFI"}
    make_disk(wd / "boot.fat", files, 24 << 20)
    verify_disk(wd / "boot.fat", files)
    machine = ["-M", "virt,accel=tcg", "-m", "3072"]
    if high:
        machine = ["-M", "virt,accel=tcg,acpi=on", "-m", "size=3072M,slots=1,maxmem=40G",
                   "-object", "memory-backend-ram,id=top,size=256M,prealloc=off",
                   "-device", "pc-dimm,memdev=top,addr=0x9f0000000"]
    command = ["qemu-system-aarch64", *machine, "-cpu", "cortex-a72",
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
            observe(vm, wd, image, high, out)
        finally:
            if vm.poll() is None:
                vm.terminate()
            vm.wait(timeout=10)
            if (wd / "serial").exists():
                (out / "serial.log").write_bytes((wd / "serial").read_bytes())


if __name__ == "__main__":
    for high, folder in ((False, "during-paging"), (True, "after-paging")):
        out = Path(folder)
        out.mkdir()
        with tempfile.TemporaryDirectory() as tmp:
            run(Path(tmp), high, out)
