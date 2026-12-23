"""Offline AArch64 test for the muyu RAM / 04 compression study. Python 3.12."""
# SPDX-License-Identifier: MIT
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time

from pack import DISK_SIZE, FIXED, digest, make_disk, require, run, verify_disk

INPUTS = {
    **FIXED,
    "UniXNU.efi": "b5e061df1396015b137c2691321366634d8cc84ca629bb899496082c505b5408",
    "unixnu.toml": "aa3894dfe41f168154576a1e70591b2f689ea052772e4449bba95ef6905019ac",
    "gki.raw": "276924ebf7ce7594dadb2fea9bae554ec8ebd9447b67d091c99840c0da80ecd1",
    "GKI.efi.z": "94fea6eba8152804c2ab93f7fbec44e0d81ea23198b8f1f95b679f0024f14130",
    "Image.efi.z": "820ef634ace7927e13af7c652f50726339c9912f088db800dcb6d4628bc1bddf",
}
FILES = {"UniXNU.efi": "BOOT/BOOTAA64.EFI", "unixnu.toml": "UniXNU/unixnu.toml",
         "muyu.dtb": "muyu/muyu.dtb", "probe.efi": "muyu/Image",
         "GKI.efi.z": "muyu/GKI.z", "Image.efi.z": "muyu/Linux.z"}


def observe_start(trace, original):
    # _text .. start_kernel offset from #11 System.map. Match four instructions.
    offset = 0x1c80954
    with open(original, "rb") as f:
        f.seek(offset)
        expected = f.read(16)
    # Without a host disassembler QEMU groups several instructions per address.
    words = []
    for base, block in re.findall(r"0x([0-9a-f]{16}):\s+(?:OBJD-T: )?([0-9a-f]{8,64})\b", trace):
        if len(block) % 8 == 0:
            words.extend((f"{int(base, 16) + j//2:016x}", block[j:j+8]) for j in range(0, len(block), 8))
    for i, (pc, _) in enumerate(words):
        addr = int(pc, 16)
        if (addr - offset) % 0x200000:
            continue
        group = words[i:i+4]
        if any(int(p, 16) != addr + 4*j for j, (p, _) in enumerate(group)):
            continue
        for order in ("little", "big"):
            if b"".join(int(w, 16).to_bytes(4, order) for _, w in group) == expected:
                print("start_kernel", pc, expected.hex())
                return True
    return False


def exercise(folder, disk, mode):
    log, trace = folder / "serial", folder / "trace"
    cmd = ["qemu-system-aarch64", "-M", "virt,accel=tcg", "-cpu", "cortex-a72",
           "-m", "1024", "-bios", os.environ["QEMU_EFI"], "-device", "virtio-gpu-pci",
           "-device", "qemu-xhci", "-device", "usb-kbd", "-display", "none",
           "-drive", f"if=none,id=boot,file={disk},format=raw,snapshot=on",
           "-device", "virtio-blk-pci,drive=boot", "-serial", "file:" + str(log),
           "-monitor", "none", "-net", "none", "-no-reboot",
           "-d", "in_asm", "-D", str(trace), "-dfilter", "0xffff800000000000..0xffffffffffffffff"]
    with subprocess.Popen(cmd) as vm:
        try:
            deadline = time.monotonic() + 95
            while vm.poll() is None and time.monotonic() < deadline:
                time.sleep(0.2)
                if not log.exists():
                    continue
                data = log.read_text(errors="replace")
                if "menu: entry 0 returned" in data:
                    require(mode == "bad-linux" and "lab: packed data rejected" in data and
                            "lab: GKI loaded and unloaded" in data and "lab: starting" not in data and
                            data.count("lab: decompressed and CRC checked") == 1 and
                            "entry 0 returned Compromised Data" in data, "unexpected return")
                    if "timeout 0" in data:
                        break
                if "lab: starting Omarchy only" in data:
                    if mode == "bad-gki":
                        require("lab: GKI unavailable" in data and "lab: packed data rejected" in data
                                and "lab: GKI loaded" not in data and
                                data.count("lab: decompressed and CRC checked") == 1, "GKI rejection")
                    else:
                        require(mode == "ok" and "lab: GKI loaded and unloaded" in data and
                                data.count("lab: decompressed and CRC checked") == 2, "incomplete checks")
                    with trace.open("rb") as insns:
                        if observe_start(insns.read(4 << 20).decode(errors="replace"), "Image"):
                            break
            else:
                raise RuntimeError("VM stopped or timed out")
            require("timeout 15" in data and "muyu: start 0" in data, "picker")
        finally:
            if vm.poll() is None:
                vm.terminate()
            vm.wait(timeout=10)
            if log.exists():
                print(log.read_text(errors="replace")[-1700:])
    print("PASS", mode)


def main(mode):
    require(mode in ("ok", "bad-gki", "bad-linux"), "expected ok, bad-gki or bad-linux")
    os.environ.update(SOURCE_DATE_EPOCH="1797986544", TZ="UTC")
    for name, expected in INPUTS.items():
        require(digest(name) == expected, name)
    with tempfile.TemporaryDirectory() as d:
        folder = Path(d)
        disk = folder / "test.fat"
        make_disk(disk, FILES, DISK_SIZE)
        require(disk.stat().st_size == 0x3cd0000, "unexpected size")
        verify_disk(disk, FILES)
        run("mdir", "-i", disk, "::/EFI/muyu")
        print("FAT", disk.stat().st_size, digest(disk))
        for name, raw in [("GKI", "gki.raw"), ("Image", "Image")]:
            s = folder / (name + ".z")
            dest = folder / name
            run("mcopy", "-i", disk, "::/EFI/" + FILES[name + ".efi.z"], s)
            run("TianoCompress", "-d", "--uefi", "-o", dest, s)
            require(digest(dest) == INPUTS[raw], raw)
            print("expanded", name, dest.stat().st_size, digest(dest))
        if mode in ("bad-gki", "bad-linux"):
            # Change only a temporary FAT file, before the UEFI app validates it.
            target = "GKI.efi.z" if mode == "bad-gki" else "Image.efi.z"
            test = folder / (target.split(".")[0] + ".z")
            with test.open("r+b") as f:
                f.seek(1024)
                b = f.read(1)[0]
                f.seek(1024)
                f.write(bytes([b ^ 1]))
            run("mcopy", "-o", "-i", disk, test, "::/EFI/" + FILES[target])
        exercise(folder, disk, mode)


if __name__ == "__main__":
    main(sys.argv[1])
