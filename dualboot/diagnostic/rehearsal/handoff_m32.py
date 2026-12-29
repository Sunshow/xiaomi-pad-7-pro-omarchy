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
from pack32 import EMPTY, FAT, OFFSET, SIZE, TRIAL, checked, disk_for
from compress32 import kernel
from handoff_m19 import command, start_pc, EFI

TREE = {"el1": "f9cd16afe2d3541ba00038ba7d306d6d29cfab034203db4956f7a2027c88a8ba",
        "el2": "ee72f13146de889051ded925a73206361f4882664fccfbc89522349aa594dda4"}
RESERVED = {"el1": "ab67cc3069fa132490f70d6214be0e5033ab5937ff103811ff7664cff5b3358a",
            "el2": "9da0f0b93f76f0b5074d759704b703d0ad63a992d4a0acc354e151e893e0b177"}
FB = 0xe3940000
def symbol_offsets():
    data = Path("System.map").read_bytes()
    require(hashlib.sha256(data).hexdigest() ==
            "2aed40bcfc48b0152c6fccde2e55f8a37ced89cb76adb47a54626453a84a452d", "System.map")
    fixed = {"_text": 0, "linux_banner": 0x1734d08, "kimage_voffset": 0x1bc3000,
             "__start_notes": 0x1c70cac, "__stop_notes": 0x1c70d00,
             "muyu_layout": 0x1d58040, "mmu_enabled_at_boot": 0x1d59b88,
             "init_uts_ns": 0x3c15e40, "__log_buf": 0x3c88128}
    symbols = {}
    for line in data.decode().splitlines():
        addr, _, name = line.split(maxsplit=2)
        if name in fixed or name == "start_kernel":
            require(name not in symbols, name)
            symbols[name] = int(addr, 16)
    offsets = {name: n - symbols["_text"] for name, n in symbols.items()}
    require(all(offsets.get(k) == v for k, v in fixed.items()), "kernel offsets")
    return offsets


START = symbol_offsets()["start_kernel"]
CMD = b"Run /init as init process"
PANIC = b"Kernel panic"


def observe(vm, wd, image, out, mode, reserved, record):
    original = mode == "original"
    checked_clear = False
    expect_xbc, expect_extra = 0, 0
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
            require(snapshot(base + 0x1d59b88, 8) == bytes(8), "MMU enabled at native entry")
            pa = (base - int.from_bytes(snapshot(base + 0x1bc3000, 8), "little")) % (1 << 64)
            require(0x40000000 <= pa <= 0x100000000-0x3e30000 and pa % (2 << 20) == 0, hex(pa))
            print("PA", hex(pa), "MMU off, aligned")
            for name, off, n in [("banner", 0x1734d08, 218), ("uts", 0x3c15f03, 53),
                                 ("notes", 0x1c70cac, 84)]:
                data = snapshot(base+off, n)
                require(data == image[off:off+n] == snapshot(pa+off, n, True), name)
                if name != "notes":
                    require(b"#M32 SMP" in data, name)
                print(name, data.hex() if name == "notes" else data)
            raw = snapshot(pa + 0x1d58040, 192, True)
            probe, geometry = struct.unpack("<2Q", snapshot(pa+0x1d58040+143*8,16,True))
            print("probe", hex(probe), "geometry", hex(geometry), flush=True)
            expected_probe = {"control": 3, "original": 1, "flip-dt": 23, "flip-rd": 15,
                              "inert-crc": 31}.get(mode, 0x7fffff)
            require(probe == expected_probe and geometry == 0, "placement result")
            guard, packed, hw, pointers = struct.unpack("<4Q", snapshot(pa+0x1d58040+145*8,32,True))
            print("rehearsal", *(hex(v) for v in (guard,packed,hw,pointers)), flush=True)
            wanted = (0x10fff, 0x600, 0xf88) if probe == 0x7fffff else (0, 0, 0)
            require((guard, hw, pointers) == wanted, "guard, hardware and pointers")
            require(40 <= packed <= 0x200000 if guard == 0x1ffff else packed == 0, "tree size")
            valid = reserved and mode not in ("flip-dt", "flip-rd")
            request = struct.unpack("<6Q", snapshot(pa + 0x1d58040 + 1096, 48, True))
            require(request == (0, 0, 0, 0, 0, 0), "dynamic request details")
            stats = snapshot(pa + 0x1d58040 + 1984, 64, True)
            desc, wb, conventional, kinds, flags, counts, declared, requested = struct.unpack("<8Q", stats)
            print("regions", tuple(hex(i) for i in struct.unpack("<8Q", stats)))
            require(desc >> 16 == 0xff and 0 < desc & 65535 <= 4096 and
                    0 < conventional <= wb <= (3072 << 8), "EFI counters")
            require(kinds == (0x0080008000010080 if reserved else 0x0080008000800080),
                    "EFI memory types")
            require((flags, counts, declared, requested) == (0x63 if valid else 0, 0, 0, 0),
                    "original tree traversal")
            # simulate.py ends its artificial trailer with three extra NULs.
            # It should not be read by the unpadded mode diagnostic.
            n, cmd, cfg = (1, 1, 0) if valid else (0, 0, 0)
            record = bytearray(record)
            require(record[60:64]+record[68:72] == bytes(8), "fields already set")
            struct.pack_into("<I", record, 60, n)
            struct.pack_into("<HH", record, 68, cmd, cfg)
            print("mode fields", struct.unpack_from("<I", raw, 60), struct.unpack_from("<HH", raw, 68))
            tree, line, shape, trial, detail, shadow = int(valid), int(valid), 0, 255, 0, 0
            require(raw[:112] == record[:112] and raw[120:128] == record[120:128], "report")
            check = struct.unpack_from("<Q", raw, 112)[0]
            expected_check = (0x2103 - int(mode == "flip-dt") - 2*int(mode == "flip-rd")) if reserved else 0
            parts = 17 if expected_check == 0x2103 else 0
            require(check == (expected_check | parts << 16), "post-EFI CRC and parts")
            check &= 0xffff
            cnt, types, first, span, total, magic, src, dst = struct.unpack("<8Q", raw[128:])
            print("map", cnt, hex(types), hex(first), hex(span), hex(total), hex(magic), hex(src), hex(dst))
            require(magic == 0x45464921 and cnt and dst == pa and src, "final map")
            if reserved:
                require((cnt, types, first, span, total) == (1, 1, 0xb6000000, 0x2000000, 0x2000000),
                        "EFI did not reserve interval")
                require(snapshot(0xb6001000, 8, True) == struct.pack("<Q", 0x51454d5552535631),
                        "no first/last-page test")
            else:
                require(total == 0 and not types & 1, "unexpected reservation")
            command(vm, "cont")
        messages = snapshot(pa + 0x3c88128, 1 << 17, True)
        if not checked_clear and b"M32 view=" in messages and b"M32 guard=" in messages:
            command(vm, "stop")
            b = snapshot(pa + 0x1d58040, 2048, True)
            require(b[:192] == raw and b[192:] == bytes(1856), "diagnostic copy not cleared")
            print("private report cleared while first 192 bytes remain")
            checked_clear = True
            command(vm, "cont")
        if CMD in messages or PANIC in messages:
            break
    command(vm, "stop")
    (out / "printk.bin").write_bytes(messages)
    require(base is not None, "no start_kernel")
    require(snapshot(FB + 0x1b00000, 4, True) == b"7SXE", "no exit notification")
    for tag in (b"picker 3200x2136 timeout 15", b"muyu: start 0", b"boot: starting"):
        require(log.read_bytes().count(tag) == 1, str(tag))
    expected = [f"M32 EFI count={cnt} types={types:x} first={first:x}+{span:x} reserved={total:x} checked={magic:x}",
                f"M32 Linux src={src:x} dst={dst:x}"]
    if not original:
        expected += ["M32 DT=b68b0000+ef5cb RD=b6ab1000+154d844 status=150342422d2d5959 flags=0",
                     "M32 dynamic=0 memreserve=0 cells=0/0/0 span=3fd8000 from=a8000000 mark=4d3231"]
    expected += [f"M32 in-place checked={int(bool(check))} DT={check & 1} RD={(check >> 1) & 1}"]
    expected += [f"M32 parts trailer={parts & 1} vendor=0 stock=0 prefix=0 slotB={parts >> 4} normal=0 exact=0"]
    expected.append("M32 gap=0 cfg=0 zero=0 page=0")
    expected.append(f"M32 args={n} cmd={cmd:04x} cfg={cfg:04x}")
    if not original:
        require(checked_clear, "missing clear check")
        expected.append(f"M32 probe={probe:016x} geometry={geometry:04x}")
        expected.append(f"M32 guard={guard:016x} treecopy={packed:016x} board={hw:016x} paircopy={pointers:016x}")
        expected.append(f"M32 XBC={expect_xbc:05x} cmdextra={expect_extra:02x}")
        expected.append("M32 sources status=ff rows=0 seen=0000 nested=0000 known=0000 arrays=0000 storage=00 kinds=0000000000000000")
        expected.append("M32 sandbox=ff pair=00000/00000")
        expected.append("M32 dynamic-ranges counts=0000000000000000 flags=0000000000000000 free=0 hits=0000000000000000 align=0 largest=0")
        expected.append(f"M32 ranges desc={desc:x} wb={wb} conventional={conventional} types={kinds:016x}")
        expected.append(f"M32 banks masks={flags:x} counts={counts:016x} declared={declared:x} requested={requested:x}")
        expected.append(f"M32 tree={tree:04x} line={line:04x} shape={shape:02x} trial={trial:02x} dup={detail:06x} copy={shadow:05x}")
        expected.append("M32 view=ff zeros=0 rows=0 parents=0000 children=0 pair=00000/00000")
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
        print("PASS menu, ExitBootServices, #M32, native entry, Run /init as init process")


def run(wd, mode, out):
    data = checked(Path("ram04-m32.img").read_bytes(), SIZE, TRIAL)
    menu = checked(Path("UniXNU.efi").read_bytes(), 676864,
                   "b5e061df1396015b137c2691321366634d8cc84ca629bb899496082c505b5408")
    reserved = mode in ("inert-crc", "flip-dt", "flip-rd", "el1", "el2", "a710")
    if reserved:
        panel = checked(Path("reserved.efi").read_bytes(), 680960,
                        "7a35d7c099e69ddfe54c32280bfcc29c5217ed25f1a2c024178c9cd5b90bab6f")
    else:
        panel = checked(Path("panel.efi").read_bytes(), 680448,
                    "63ef7cbbc81b5321cc02f66d031b76b197b6de1d847a60b3b0bec32d3612f68c")
    require(panel.count(menu) == 1, "panel menu")
    fat = data[FAT:FAT+DISK_SIZE]
    require(mode in ("inert-crc", "flip-dt", "flip-rd", "el1", "el2", "a710",
                     "control", "original", "bad-packed", "bad-report"), "mode")
    level = "el1" if mode in ("el1", "original") else "el2"
    record = EMPTY
    image = kernel("board" if mode == "original" else level)
    if mode != "original":
        fat = disk_for(level, wd)
        record = checked(Path("report21.bin").read_bytes(), len(EMPTY),
                         "e156b6c9066b49892a038c44712378f70ae7f3ea6c19ec0805aad00c925bd712")
        pos = fat.index(EMPTY)
        fat = bytearray(fat.replace(EMPTY, record))
        if mode == "inert-crc":
            gki = checked(Path("GKI.z").read_bytes(), 14774505,
                          "94fea6eba8152804c2ab93f7fbec44e0d81ea23198b8f1f95b679f0024f14130")
            require(fat.count(gki)==1, "inert sample")
            fat[fat.index(gki)+128] ^= 1
        if mode == "bad-report":
            fat[pos+184] ^= 1
        if mode == "bad-packed":
            fat[fat.index(Path("linux-" + level + ".z").read_bytes())+40000000] ^= 1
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
    if reserved:
        for name, addr, size, digest, flip in [
            ("synthetic-tree", 0xb68b0000, 0xef5cb,
             "4074df5e8896e7552f10462f6ae6641be4da1a86f670cb2d93bf48ffc8a023fe", "flip-dt"),
            ("synthetic-ramdisk", 0xb6ab1000, 0x154d844,
             "d00f5f7bc62d5aede1e7a6f72bc72b8ffb37684fb19e6f70f81a3c15a8ffba1a", "flip-rd"),
        ]:
            sample = bytearray(checked(Path(name).read_bytes(), size, digest))
            if flip == mode:
                sample[-1] ^= 1
            (wd/name).write_bytes(sample)
            args += ["-device", f"loader,file={name},addr={addr:#x},force-raw=on"]
    for name in ("boot", "data"):
        args += ["-drive", f"if=none,id={name},file={name}.fat,format=raw,readonly=on",
                 "-device", "virtio-blk-pci,drive=" + name]
    with subprocess.Popen(args, text=True, cwd=wd, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as vm:
        try:
            if mode.startswith("bad-"):
                deadline = time.monotonic()+42
                log = wd / "serial"
                while vm.poll() is None and time.monotonic() < deadline:
                    if log.exists() and b"UNIXNU: muyu: StartImage:" in log.read_bytes():
                        break
                    time.sleep(.1)
                events = log.read_bytes()
                code = b"(1B)" if mode == "bad-packed" else b"(21)"
                errors = [v for v in events.splitlines() if b"UNIXNU: muyu: StartImage:" in v]
                require(len(errors)==1 and code in errors[0].upper() and b"Read:" in errors[0], str(errors))
                print("PASS return to menu", errors[0].decode())
            else:
                observe(vm, wd, image, out, mode, reserved, record)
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
