"""Compare the native handoff to #M10 in an isolated ARM virt guest."""
# SPDX-License-Identifier: MIT
import sys
import hashlib
import json
import os
import re
from pathlib import Path
import subprocess
import tempfile
import time

from PIL import Image

from marker import (BOOT_SIZE, FAT_START, FAT_END, IMAGE_OFFSET, IMAGE_SIZE,
                    read_checked, require)
from pack import make_disk, verify_disk
from pack_m10 import TRIAL as M10
from pack_m11 import TRIAL as M11
from pack_m12 import TRIAL as M12
from pack_m13 import TRIAL as M13
from pack_m14 import TRIAL as M14
from pack_m15 import TRIAL as M15
from panel_boot import execute, FB, STRIDE, EVENT
from verify_handoff import START, start_pc


# Offsets apply to #M10 through #M15 Image and System.map.
MARKERS = {"banner": (0x1738e2d, 53), "uts": (0x3c15f03, 53), "buildid": (0x1c74cbc, 20)}
MMU_AT_BOOT = 0x1d59370
LOG_BUF = 0x3c88128
CMD = "Run /init as init process"
PANIC = "Non-EFI boot detected with MMU and caches enabled"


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


def observe(vm, wd, image, version, mode, out):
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
    prefix = version.upper()
    targets = [prefix + " " + tag for tag in ("A2", "A6", "B2", "C5 end early console", "C6 device")]
    trace, log = wd / "trace", wd / "serial"
    base = mmu = panel = None
    seen = set()
    while vm.poll() is None and time.monotonic() - started < 55:
        time.sleep(0.005 if base is not None else 0.04)
        if not log.exists() or b"boot: starting" not in log.read_bytes():
            continue
        if base is None:
            with trace.open("rb") as f:
                pc = start_pc(f.read(4 << 20), image[START:START+16])
            if not pc:
                continue
            print("start_kernel", hex(pc))
            base = pc - START
            mmu = int.from_bytes(snapshot(base + MMU_AT_BOOT, 8), "little")
            print("mmu_enabled_at_boot", hex(mmu))
        messages = snapshot(base + LOG_BUF, 1 << 17)
        for tag in targets + [prefix + " C9 initramfs", CMD, PANIC]:
            if tag not in seen and tag.encode() in messages:
                print(f"{time.monotonic()-started:.2f}s guest printk", tag)
                seen.add(tag)
        if mode == "unchanged" and b"Kernel panic" in messages:
            break
        if panel is None and targets[3] in seen:
            execute(vm, "stop")
            panel = pixels(0, 2136)
            execute(vm, "cont")
        if mode in ("trap", "sample") and b"Kernel panic" in messages:
            # printk publishes the record before the console has finished
            # rendering it. Wait for a later boot-time panic record.
            if b"Rebooting in 20 seconds" in messages:
                break
            continue
        if CMD in seen or PANIC in seen or b"Kernel panic" in messages:
            break
    require(base is not None, "no kernel trace")
    execute(vm, "stop")
    require(snapshot(EVENT, 4, True) == b"7SXE", "no exit event")
    require(b"picker 3200x2136 timeout 15" in log.read_bytes(), "menu")
    for label, (off, size) in MARKERS.items():
        data = snapshot(base + off, size)
        require(data == image[off:off+size], label)
        print(label, data.hex() if label == "buildid" else data)
    (out / "printk.bin").write_bytes(messages)
    (out / "mmu.txt").write_text(hex(mmu) + "\n")
    if panel is None:
        panel = pixels(0, 2136)
    panel.save(out / "qemu-earlycon.png")
    text = decode(panel, image)
    (out / "qemu-earlycon.txt").write_text(text)
    print("panel RGB SHA-256", hashlib.sha256(panel.tobytes()).hexdigest())
    print("panel milestones", [t for t in targets if t in text])
    require((mmu != 0) == (version == "m10"), "unexpected MMU state")
    if mode == "unchanged":
        require("synchronous external abort" in text and "paging_init+" in text, "muyu vs virt map")
        require(b"paging_init+" in messages and b"Kernel panic" in messages, "test boundary")
        print("PASS original FAT, menu, exit, native entry and expected virt map boundary")
        return
    if version == "m15":
        # The device only shows sample data. In the guest, also verify each
        # field against the code in physical RAM, independently of the VA.
        expected = {"sample": ["X0"], "trap": ["T0", "T1", "T2"]}.get(
            mode, ["T0", "T1", "T2", "T3"])
        samples = re.findall(r"M15 ([TX][0-3]) kernfs mismatch=([0-9a-f]+) base=([0-9a-f]+) "
                             r"words=([0-9a-f]{8}(?: [0-9a-f]{8}){3})", text)
        require([row[0] for row in samples] == expected, "sample sequence")
        load = int(samples[0][2], 16)
        require(0x40000000 <= load <= 0x100000000 - 0x3e30000 and not load % (2 << 20),
                "guest Image range")
        words = snapshot(load + 0x40391c, 20, True)
        require(words == snapshot(base + 0x40391c, 20), "text translation")
        require(snapshot(load + MARKERS["buildid"][0], 20, True) ==
                image[MARKERS["buildid"][0]:MARKERS["buildid"][0] + 20], "physical build ID")
        for stage, mask, addr, data in samples:
            observed = b"".join(int(word, 16).to_bytes(4, "little") for word in data.split())
            require(int(addr, 16) == load and observed == words[:16], "sample vs guest RAM")
            require(int(mask, 16) == (1 if mode == "sample" else 0), "sample mask")
            require(f"M15 {stage} kernfs mismatch={mask} base={addr} words={data}".encode()
                    in messages, "missing printk sample")
        print("PASS guest VA, PA, build ID, printk and pixels", expected, hex(load), words.hex())
    if mode in ("sample", "trap"):
        require(b"Kernel panic" in messages and CMD not in seen, "expected diagnostic stop")
        if mode == "sample":
            needles = ["M15 X0 kernfs mismatch=1", "words=2518e3e0",
                       "kernfs sample differs from the build"]
            require(b"M15 A1" not in messages, "continued after mismatch")
        else:
            needles = ["M15 T2 kernfs mismatch=0", "66000000 -- SVE",
                       "Code: d503233f a9be7bfd 910003fd a90153f3 (2518e3e0)",
                       "kernfs_next_descendant_post+0x10/0xc8", "kernfs_activate+0x54/0x78"]
            require(b"M15 T3" not in messages, "continued after SVE")
        for token in needles:
            require(token.encode() in messages and token in text, token)
            print("PASS guest only", mode, token)
    if version in ("m14", "m15") and mode not in ("sample", "trap"):
        for i in range(4):
            token = f"{prefix} T{i} kernfs mismatch=0"
            require(token.encode() in messages and token in text, token)
            print("PASS", token)
    if version in ("m13", "m14", "m15"):
        # Match the enlarged glyphs against the embedded font.
        bits = image[0x13532e8:0x13532e8 + 16384]
        tag = {"sample": b"X0", "trap": b"T2"}.get(mode, b"C5")
        for k, char in enumerate(tag):
            mask = Image.frombytes("1", (16, 32), bits[64*char:64*(char+1)])
            expected = Image.new("RGB", (16, 32), "#12110e")
            expected.paste("#ffcc33", mask=mask)
            actual = panel.crop((128*k, 0, 128*(k+1), 256))
            require(actual.tobytes() == expected.resize((128, 256), Image.NEAREST).tobytes(), "tag")
        print("PASS", tag.decode(), "enlarged pixels")
    if mode in ("sample", "trap"):
        return
    require(all(tag in seen for tag in targets), "checkpoints")
    require(b"early framebuffer remap failed" not in messages, "remap")
    require(b"bootconsole [efifb0] disabled" in messages, "console handover")
    require(b"efi: UEFI not found" in messages, "non-EFI path")
    require((b"Booted with MMU enabled!" in messages) == (version == "m10"), "warning")
    require((PANIC in seen) == (version == "m10"), "panic")
    if version in ("m11", "m12", "m13", "m14", "m15"):
        require(CMD in seen and prefix + " C9 initramfs" in seen, "/init")
        require(b"Kernel panic" not in messages, "unexpected panic")
        require(b"Kernel image misaligned" not in messages, "alignment")
    else:
        require(b"Kernel panic" in messages and CMD not in seen, "control")
    print("PASS", version, mode, "virtual DT, menu, exit, MMU and boot path")


def run(wd, version, mode, out):
    boot = read_checked(Path(f"ram05-{version}.img"), BOOT_SIZE, {"m10": M10, "m11": M11, "m12": M12, "m13": M13, "m14": M14, "m15": M15}[version])
    image = boot[IMAGE_OFFSET:IMAGE_OFFSET+IMAGE_SIZE]
    menu = read_checked(Path("UniXNU.efi"), 677376,
                        "63988de791211f7ad4b8b0b7c6d712b6ab1a5c71c61761f7aa32c60730a2d39b")
    read_checked(Path("panel.efi"), 680960,
                 "5935d747a04435332d02d93afb8627c97ec260be94eae62a86b545621af92502")
    require(Path("panel.efi").read_bytes().count(menu) == 1, "wrong embedded menu")
    fat = boot[FAT_START:FAT_END]
    if mode != "unchanged":
        level = "el2" if mode in ("sample", "trap", "a710") else mode
        dt = Path(f"virt-{level}.dtb").read_bytes()
        old = Path("muyu.dtb").read_bytes()
        require(len(dt) < len(old) and image.count(old) == 1 and
                image.index(old) == 0x12c0c88 and fat.count(image) == 1, "DTB")
        fat = fat.replace(image, image.replace(old, dt.ljust(len(old), b"\0")))
    # Negative controls only exist on the temporary, virt-DTB guest disk.
    # Never modify or emit an Android boot image here.
    if mode in ("sample", "trap"):
        require(version == "m15", "M15 controls only")
        offset = IMAGE_OFFSET - FAT_START + 0x40391c
        require(fat[offset:offset+20].hex() == "3f2303d5fd7bbea9fd030091f35301a9f30301aa",
                "unexpected kernfs text")
        if mode == "trap":
            offset += 16
        fat = fat[:offset] + bytes.fromhex("e0e31825") + fat[offset+4:]  # ptrue p0.b
    (wd / "data.fat").write_bytes(fat)
    files = {"panel.efi": "BOOT/BOOTAA64.EFI"}
    make_disk(wd / "boot.fat", files, 24 << 20)
    verify_disk(wd / "boot.fat", files)
    options = "virt,accel=tcg,acpi=on,virtualization=" + ("off" if mode in ("el1", "unchanged") else "on")
    machine = ["-M", options + ",gic-version=3", "-m", "3072"]
    cpu = "cortex-a710" if mode in ("sample", "trap", "a710") else "cortex-a72"
    command = ["qemu-system-aarch64", *machine, "-cpu", cpu,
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
            observe(vm, wd, image, version, mode, out)
        finally:
            if vm.poll() is None:
                vm.terminate()
            vm.wait(timeout=10)
            if (wd / "serial").exists():
                (out / "serial.log").write_bytes((wd / "serial").read_bytes())


if __name__ == "__main__":
    version, mode, dest = sys.argv[1:]
    require(version in ("m10", "m11", "m12", "m13", "m14", "m15") and (
        mode in ("el1", "el2", "unchanged") or
        (version == "m15" and mode in ("sample", "trap", "a710"))), "test case")
    out = Path(dest)
    out.mkdir()
    with tempfile.TemporaryDirectory() as tmp:
        run(Path(tmp), version, mode, out)
