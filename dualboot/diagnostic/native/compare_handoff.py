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


# Offsets apply to #M10 through #M18 Image and System.map.
MARKERS = {"banner": (0x1738e2d, 53), "uts": (0x3c15f03, 53), "buildid": (0x1c74cbc, 20)}
MMU_AT_BOOT = 0x1d59370
M16_START = 0x1c80bc4
M16_MMU = 0x1d5a3a8
M16_CASES = {"sysctl": "D0", "record": "L0", "kernfs": "D0"}
M16_DATA = bytes.fromhex("00000001" + "00000002" * 4)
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
    start = M16_START if version == "m16" else START
    mmu_off = M16_MMU if version == "m16" else MMU_AT_BOOT
    faults = M16_CASES if version == "m16" else {}
    if version in ("m17", "m18"):
        import guest_m17
        layout = guest_m17.M18_LAYOUT if version == "m18" else guest_m17.LAYOUT
        start = layout["start_kernel"]
        mmu_off = layout["mmu_enabled_at_boot"]
        faults = guest_m17.M18_CASES if version == "m18" else guest_m17.CASES
    prefix = version.upper()
    targets = [prefix + " " + tag for tag in ("A2", "A6", "B2", "C5 end early console", "C6 device")]
    trace, log = wd / "trace", wd / "serial"
    base = mmu = panel = None
    # init.data becomes allocator memory before /init. Snapshot while
    # stopped at C5, or at the intentional pre-scheduler diagnostic panic.
    def early_records():
        if version in ("m17", "m18") and mode != "unchanged":
            return guest_m17.early(snapshot, base, version)
        if version != "m16" or mode in ("record", "unchanged"):
            return []
        return [snapshot(base + off, 64) for off in
                (0x1d58010, 0x1d58050, 0x1d58090, 0x1d58800, 0x1d59000)]

    records = []
    seen = set()
    while vm.poll() is None and time.monotonic() - started < 55:
        time.sleep(0.005 if base is not None else 0.04)
        if not log.exists() or b"boot: starting" not in log.read_bytes():
            continue
        if base is None:
            with trace.open("rb") as f:
                pc = start_pc(f.read(4 << 20), image[start:start+16], start)
            if not pc:
                continue
            print("start_kernel", hex(pc))
            base = pc - start
            mmu = int.from_bytes(snapshot(base + mmu_off, 8), "little")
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
            records = early_records()
            panel = pixels(0, 2136)
            execute(vm, "cont")
        if (mode in ("trap", "sample") or mode in faults) and b"Kernel panic" in messages:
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
        records = early_records()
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
    if version in ("m17", "m18"):
        guest_m17.observe(image, mode, panel, text, messages, snapshot, base, records, out, version)
        if mode in faults:
            require(CMD not in seen and (prefix + " W5").encode() not in messages and
                    (prefix + " T0").encode() not in messages and b"Kernel panic" in messages, "late stop")
    if version == "m16":
        match = re.search(r"M16 source=([0-9a-f]+) target=([0-9a-f]+)", text)
        require(match and match[0].encode() in messages, "M16 addresses")
        source, load = [int(t, 16) for t in match.groups()]
        require(0x40000000 <= load <= 0x100000000 - 0x3e30000 and not load % (2 << 20),
                "M16 guest Image range")
        print("M16 source and target", hex(source), hex(load))
        sysctl = image[0x3ffb88:0x3ffba0]
        kernfs = image[0x403918:0x403930]
        if mode == "sysctl":
            sysctl = M16_DATA + sysctl[20:]
        elif mode == "kernfs":
            kernfs = kernfs[:4] + bytes.fromhex("e0e31825") + kernfs[8:]
        for offset, data in ((0x3ffb88, sysctl), (0x403918, kernfs),
                             (0x1c74cbc, image[0x1c74cbc:0x1c74cd0])):
            require(snapshot(load + offset, len(data), True) == data, "M16 physical window")
            require(snapshot(base + offset, len(data)) == data, "M16 virtual window")
        if mode != "record":
            require(len(records) == 5, "early samples missing")
            (out / "early.bin").write_bytes(b"".join(records))
            for stage, entry in enumerate(records):
                require(entry[:48] == sysctl + kernfs and
                        int.from_bytes(entry[48:52], "little") == 0x4d16 and
                        int.from_bytes(entry[56:], "little") == (source if not stage else load),
                        f"M16 early record {stage}")
        if mode in faults:
            require(CMD not in seen and b"M16 W5" not in messages and
                    b"M16 A1" not in messages and b"Kernel panic" in messages,
                    "must stop before scheduler")
            signals = {
                "sysctl": ["M16 D0 mask=01f", "sysctl 01000000 02000000 02000000 02000000 02000000 54000280"],
                "kernfs": ["M16 D0 mask=080", "kernfs d65f03c0 2518e3e0 a9be7bfd 910003fd a90153f3 aa0103f3"],
                "record": ["M16 L0 missing or inconsistent sample", "incomplete handoff record"],
            }
            for signal in signals[mode]:
                require(signal.encode() in messages and signal in text, signal)
                print("PASS", signal)
        else:
            for phase in range(5, 9):
                signal = f"M16 W{phase} sysctl+kernfs match"
                require(signal.encode() in messages and signal in text, signal)
            require(b"M16 D" not in messages and b"M16 L" not in messages, "unexpected warning")
            print("PASS M16 early records, windows, build ID, W5-W8 and guest VA/PA")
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
    if version in ("m14", "m15", "m16", "m17", "m18") and mode not in ("sample", "trap", *faults):
        for i in range(4):
            token = f"{prefix} T{i} kernfs mismatch=0"
            require(token.encode() in messages and token in text, token)
            print("PASS", token)
    if version in ("m13", "m14", "m15", "m16", "m17", "m18"):
        # Match the enlarged glyphs against the embedded font.
        bits = image[0x13532e8:0x13532e8 + 16384]
        tag = {"sample": b"X0", "trap": b"T2"}.get(mode, b"C5")
        if mode in faults:
            tag = faults[mode].encode()
        for k, char in enumerate(tag):
            mask = Image.frombytes("1", (16, 32), bits[64*char:64*(char+1)])
            expected = Image.new("RGB", (16, 32), "#12110e")
            expected.paste("#ffcc33", mask=mask)
            actual = panel.crop((128*k, 0, 128*(k+1), 256))
            require(actual.tobytes() == expected.resize((128, 256), Image.NEAREST).tobytes(), "tag")
        print("PASS", tag.decode(), "enlarged pixels")
    if mode in ("sample", "trap", *faults):
        return
    require(all(tag in seen for tag in targets), "checkpoints")
    require(b"early framebuffer remap failed" not in messages, "remap")
    require(b"bootconsole [efifb0] disabled" in messages, "console handover")
    require(b"efi: UEFI not found" in messages, "non-EFI path")
    require((b"Booted with MMU enabled!" in messages) == (version == "m10"), "warning")
    require((PANIC in seen) == (version == "m10"), "panic")
    if version in ("m11", "m12", "m13", "m14", "m15", "m16", "m17", "m18"):
        require(CMD in seen and prefix + " C9 initramfs" in seen, "/init")
        require(b"Kernel panic" not in messages, "unexpected panic")
        require(b"Kernel image misaligned" not in messages, "alignment")
    else:
        require(b"Kernel panic" in messages and CMD not in seen, "control")
    print("PASS", version, mode, "virtual DT, menu, exit, MMU and boot path")


def run(wd, version, mode, out, *, cache_trial=False):
    trials = {"m10": M10, "m11": M11, "m12": M12, "m13": M13, "m14": M14, "m15": M15}
    faults = {}
    if version == "m16":
        from pack_m16 import TRIAL
        trials[version] = TRIAL
        faults = M16_CASES
    if version in ("m17", "m18"):
        import guest_m17
        if version == "m17":
            from pack_m17 import TRIAL
            faults = guest_m17.CASES
        else:
            from pack_m18 import TRIAL
            faults = guest_m17.M18_CASES
        trials[version] = TRIAL
    boot = read_checked(Path(f"ram05-{version}.img"), BOOT_SIZE, trials[version])
    if cache_trial:
        # A different shim, identical #M18 kernel. This stage starts with
        # the guest FAT, not the shim (tested separately by test_entry.py).
        from pack_m18c import TRIAL as CACHE
        require(version == "m18", "cache experiment requires #M18")
        other = read_checked(Path("ram05-m18c.img"), BOOT_SIZE, CACHE)
        require(boot[FAT_START:FAT_END] == other[FAT_START:FAT_END], "different FAT")
        boot = other
        print("PASS #M18-C FAT identical to #M18")
    image = boot[IMAGE_OFFSET:IMAGE_OFFSET+IMAGE_SIZE]
    menu = read_checked(Path("UniXNU.efi"), 677376,
                        "63988de791211f7ad4b8b0b7c6d712b6ab1a5c71c61761f7aa32c60730a2d39b")
    read_checked(Path("panel.efi"), 680960,
                 "5935d747a04435332d02d93afb8627c97ec260be94eae62a86b545621af92502")
    require(Path("panel.efi").read_bytes().count(menu) == 1, "wrong embedded menu")
    fat = boot[FAT_START:FAT_END]
    if mode != "unchanged":
        level = "el2" if mode in ("sample", "trap", "a710", *faults) else mode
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
    if (version == "m17" and mode in faults) or (version == "m18" and mode != "unchanged"):
        fat = guest_m17.fixture(mode, image, fat, version)
    if version == "m16" and mode in M16_CASES:
        offset, data = {"sysctl": (0x3ffb88, M16_DATA),
                        "kernfs": (0x40391c, bytes.fromhex("e0e31825")),
                        "record": (0x1d58008, bytes(8))}[mode]
        pos = IMAGE_OFFSET - FAT_START + offset
        require(fat[pos:pos+len(data)] == image[offset:offset+len(data)] != data, "M16 fixture")
        fat = fat[:pos] + data + fat[pos+len(data):]
    (wd / "data.fat").write_bytes(fat)
    files = {"panel.efi": "BOOT/BOOTAA64.EFI"}
    make_disk(wd / "boot.fat", files, 24 << 20)
    verify_disk(wd / "boot.fat", files)
    options = "virt,accel=tcg,acpi=on,virtualization=" + ("off" if mode in ("el1", "unchanged") else "on")
    machine = ["-M", options + ",gic-version=3", "-m", "3072"]
    cpu = "cortex-a710" if mode in ("sample", "trap", "a710", *faults) else "cortex-a72"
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
    cache_trial = version == "m18c"
    if cache_trial:
        version = "m18"
    cases = {}
    if version in ("m17", "m18"):
        import guest_m17
        cases = guest_m17.CASES if version == "m17" else guest_m17.M18_CASES
    require(version in ("m10", "m11", "m12", "m13", "m14", "m15", "m16", "m17", "m18") and (
        mode in ("el1", "el2", "unchanged") or
        (version == "m15" and mode in ("sample", "trap", "a710")) or
        (version == "m16" and mode in ("a710", *M16_CASES)) or
        (version in ("m17", "m18") and mode in ("a710", *cases))), "test case")
    out = Path(dest)
    out.mkdir()
    with tempfile.TemporaryDirectory() as tmp:
        run(Path(tmp), version, mode, out, cache_trial=cache_trial)
