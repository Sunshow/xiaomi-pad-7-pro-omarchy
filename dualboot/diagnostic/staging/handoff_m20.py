# SPDX-License-Identifier: MIT
"""Verify the synthetic entry report and final-map evidence with generic EDK II."""
import hashlib
import json
import struct
from pathlib import Path
import subprocess
import sys
import tempfile
import time

from PIL import Image
from pack import DISK_SIZE, make_disk, require, verify_disk
from pack_m20 import EMPTY, REPORT, DTB, FAT, IMAGE, KSIZE, OFFSET, SIZE, TRIAL, checked
from handoff_m19 import command, start_pc, EFI

TREE = {"el1": "f9cd16afe2d3541ba00038ba7d306d6d29cfab034203db4956f7a2027c88a8ba",
        "el2": "ee72f13146de889051ded925a73206361f4882664fccfbc89522349aa594dda4"}
RESERVED = {"el1": "b05cd1746fa049a90e4da3bedb12e89ecda1d785183ed1b809d0d5b1de43288a",
            "el2": "3f6995628e4276ca8278618eb2d8929f56c5386cee8ced0578bab8f8f546c9c8"}
FB = 0xe3940000
START = 0x1c80954
CMD = b"Run /init as init process"
PANIC = b"Kernel panic"


def observe(vm, wd, image, out, original, reserved, record):
    def snapshot(addr, size, physical=False):
        if addr >= (1 << 63):
            addr -= 1 << 64
        command(vm, "pmemsave" if physical else "memsave",
                val=addr, size=size, filename="capture")
        data = (wd / "capture").read_bytes()
        require(len(data) == size, "short QMP read")
        return data

    require("QMP" in json.loads(vm.stdout.readline()), "QMP greeting")
    command(vm, "qmp_capabilities")
    log, trace = wd / "serial", wd / "trace"
    started = time.monotonic()
    picker = base = None
    messages = b""
    while vm.poll() is None and time.monotonic() - started < 66:
        time.sleep(0.03)
        if not log.exists():
            continue
        events = log.read_bytes()
        if b"picker 3200x2136 timeout 15" in events and picker is None:
            picker = time.monotonic()
        if picker and not (out / "menu.png").exists() and time.monotonic() - picker >= 1.4:
            data = snapshot(FB, 3200 * 2136 * 4, True)
            screen = Image.frombytes("RGB", (3200, 2136), data, "raw", "BGRX")
            screen.resize((1200, 801)).save(out / "menu.png")
            require(snapshot(FB + 0x1b00000, 4, True) == bytes(4), "early exit")
        if b"boot: starting" not in events or not trace.exists():
            continue
        if base is None:
            with trace.open("rb") as f:
                pc = start_pc(f.read(4 << 20), image[START:START+16], START)
            if not pc:
                continue
            base = pc - START
            print("start_kernel", hex(pc), "VA", hex(base), "picker to start", time.monotonic()-picker)
            # mmu_enabled_at_boot lives in .init.data and is freed before
            # /init. Read it while the initial kernel mapping is active.
            # KPTI can later remove this VA from the current translation.
            command(vm, "stop")
            require(snapshot(base + 0x1d59440, 8) == bytes(8), "MMU enabled at native entry")
            pa = (base - int.from_bytes(snapshot(base + 0x1bc3000, 8), "little")) % (1 << 64)
            require(0x40000000 <= pa <= 0x100000000-0x3e30000 and pa % (2 << 20) == 0, hex(pa))
            print("PA", hex(pa), "MMU off, aligned")
            for name, off, n in [("banner", 0x1734d08, 218), ("uts", 0x3c15f03, 53),
                                 ("notes", 0x1c70cac, 84)]:
                data = snapshot(base+off, n)
                require(data == image[off:off+n] == snapshot(pa+off, n, True), name)
                if name != "notes":
                    require(b"#M20 SMP" in data, name)
                print(name, data.hex() if name == "notes" else data)
            raw = snapshot(pa + 0x1d59040, 192, True)
            require(raw[:128] == record[:128], "report")
            cnt, types, first, span, total, magic, src, dst = struct.unpack("<8Q", raw[128:])
            print("map", cnt, hex(types), hex(first), hex(span), hex(total), hex(magic), hex(src), hex(dst))
            require(magic == 0x45464920 and cnt and dst == pa and src, "final map")
            if reserved:
                require((cnt, types, first, span, total) == (1, 1, 0xc6000000, 0x2000000, 0x2000000),
                        "EFI did not reserve interval")
                require(snapshot(0xc6001000, 8, True) == struct.pack("<Q", 0x51454d5552535631),
                        "no first/last-page test")
            else:
                require(total == 0 and not types & 1, "unexpected reservation")
            command(vm, "cont")
        messages = snapshot(pa + 0x3c88128, 1 << 17, True)
        if CMD in messages or PANIC in messages:
            break
    command(vm, "stop")
    (out / "printk.bin").write_bytes(messages)
    require(base is not None, "no start_kernel")
    require(snapshot(FB + 0x1b00000, 4, True) == b"7SXE", "no exit notification")
    for tag in (b"picker 3200x2136 timeout 15", b"muyu: start 0", b"boot: starting"):
        require(log.read_bytes().count(tag) == 1, str(tag))
    expected = [f"M20 EFI count={cnt} types={types:x} first={first:x}+{span:x} reserved={total:x} checked={magic:x}",
                f"M20 Linux src={src:x} dst={dst:x}"]
    if not original:
        expected += ["M20 DT=b00ff000+16e RD=b0100000+1580000 status=150342422d2d5959 flags=0",
                     "M20 dynamic=0 memreserve=0 refs=0/0/0 span=3fd8000 from=a8000000 mark=4d3230"]
    for msg in expected:
        require(messages.count(msg.encode()) == 1, msg)
        print("verified", msg)
    if original:
        require(PANIC in messages and b"paging_init+" in messages and CMD not in messages,
                "expected physical memory layout boundary")
        print("PASS unmodified FAT, ExitBootServices and expected board/virt paging_init boundary")
    else:
        require(CMD in messages and b"efi: UEFI not found" in messages, "/init")
        for tag in (PANIC, b"Booted with MMU enabled!", b"Kernel image misaligned",
                    b"bootconsole [efifb0]", b"M18 W", b"M18 T"):
            require(tag not in messages, str(tag))
        print("PASS menu, ExitBootServices, #M20, native entry, Run /init as init process")


def run(wd, mode, out):
    data = checked(Path("ram04-m20.img").read_bytes(), SIZE, TRIAL)
    menu = checked(Path("UniXNU.efi").read_bytes(), 676864,
                   "b5e061df1396015b137c2691321366634d8cc84ca629bb899496082c505b5408")
    reserved = mode in ("el1", "el2", "a710")
    if reserved:
        panel = checked(Path("reserved.efi").read_bytes(), 680960,
                        "f93374ca35031247d79cb8b9066c4c721a0b0b12e02e6b620d00d6cc89affbac")
    else:
        panel = checked(Path("panel.efi").read_bytes(), 680448,
                    "63ef7cbbc81b5321cc02f66d031b76b197b6de1d847a60b3b0bec32d3612f68c")
    require(panel.count(menu) == 1, "panel menu")
    fat = data[FAT:FAT+DISK_SIZE]
    image = checked(fat[OFFSET:OFFSET+KSIZE], KSIZE, IMAGE)
    require(mode in ("el1", "el2", "a710", "control", "original"), "mode")
    level = "el1" if mode in ("el1", "original") else "el2"
    record = EMPTY
    if mode != "original":
        # Only replace the built-in tree on a private generic virt disk.
        # Never save the adapted kernel or construct an Android image.
        prefix = "preserve" if reserved else "virt"
        dt = Path(f"{prefix}-{level}.dtb").read_bytes()
        old = checked(Path("muyu.dtb").read_bytes(), 66634, DTB)
        require(hashlib.sha256(dt).hexdigest() == (RESERVED if reserved else TREE)[level] and len(dt) < len(old), "virt")
        require(image.count(old) == fat.count(image) == 1, "tree or kernel")
        fat = fat.replace(image, image.replace(old, dt.ljust(len(old), b"\0")))
        record = checked(Path("report20.bin").read_bytes(), len(EMPTY),
                         "ccd25addc12b00cdd3b99921c7c82e396e5bd7a35de8990303a2f4481715430b")
        require(fat[REPORT:REPORT+192] == EMPTY, "template")
        fat = fat[:REPORT] + record + fat[REPORT+192:]
    (wd / "data.fat").write_bytes(fat)
    files = {("reserved.efi" if reserved else "panel.efi"): "BOOT/BOOTAA64.EFI"}
    make_disk(wd / "boot.fat", files, 24 << 20)
    verify_disk(wd / "boot.fat", files)
    options = "virt,accel=tcg,acpi=on,gic-version=3,virtualization=" + ("on" if level == "el2" else "off")
    cpu = "cortex-a710" if mode == "a710" else "cortex-a72"
    args = ["qemu-system-aarch64", "-M", options, "-m", "3072", "-cpu", cpu,
            "-bios", EFI, "-display", "none", "-serial", "file:serial", "-monitor", "none",
            "-qmp", "stdio", "-net", "none", "-no-reboot", "-d", "in_asm", "-D", "trace",
            "-dfilter", "0xffff800000000000..0xffffffffffffffff"]
    for name in ("boot", "data"):
        args += ["-drive", f"if=none,id={name},file={name}.fat,format=raw,readonly=on",
                 "-device", "virtio-blk-pci,drive=" + name]
    with subprocess.Popen(args, text=True, cwd=wd, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as vm:
        try:
            observe(vm, wd, image, out, mode == "original", reserved, record)
        finally:
            if vm.poll() is None:
                vm.terminate()
            vm.wait(timeout=10)
            if (wd / "serial").exists():
                (out / "serial.log").write_bytes((wd / "serial").read_bytes())


if __name__ == "__main__":
    mode, dest = sys.argv[1:]
    out = Path(dest)
    out.mkdir()
    with tempfile.TemporaryDirectory() as d:
        run(Path(d), mode, out)
