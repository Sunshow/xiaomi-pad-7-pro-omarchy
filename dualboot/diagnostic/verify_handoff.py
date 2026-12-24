"""Verify #11 vs #M6 using the unmodified FAT from each RAM / 05 image in QEMU."""
# SPDX-License-Identifier: MIT
from pathlib import Path
import re
import subprocess
import tempfile
import time

from marker import (BOOT_SIZE, CONTROL, FAT_START, FAT_END, IMAGE_OFFSET, IMAGE_SIZE,
                    RAM05, read_checked, require)
from pack import make_disk

# Offsets from _text, identical in both System.map files.
START = 0x1C80954
CHECKS = {"banner": (0x1734DAD, 52), "uts": (0x3C15F03, 52), "buildid": (0x1C6FCBC, 20)}
EFI = "/usr/share/qemu-efi-aarch64/QEMU_EFI.fd"


def start_pc(trace, expected, offset=START):
    # QEMU can print one converted word or a group of raw instruction bytes.
    words = {}
    for address, data in re.findall(rb"0x([0-9a-f]{16}):\s+(?:OBJD-T: )?([0-9a-f]{8,64})\b", trace):
        if len(data) % 8 == 0:
            for j in range(0, len(data), 8):
                words[int(address, 16) + j//2] = int(data[j:j+8], 16)
    for pc in words:
        if (pc - offset) % 0x200000:
            continue
        locations = range(pc, pc + 16, 4)
        if all(key in words for key in locations):
            for order in ("little", "big"):
                if b"".join(words[key].to_bytes(4, order) for key in locations) == expected:
                    return pc
    return None


def trial(folder, boot_path, digest, version):
    # The virtual machine boots the generic firmware and a separate drive
    # containing only the same UniXNU executable. Keep both disks read-only.
    boot = read_checked(boot_path, BOOT_SIZE, digest)
    image = boot[IMAGE_OFFSET:IMAGE_OFFSET+IMAGE_SIZE]
    require(image.startswith(version, CHECKS["uts"][0]), "wrong input version")
    (folder / "data.fat").write_bytes(boot[FAT_START:FAT_END])
    make_disk(folder / "boot.fat", {"UniXNU.efi": "BOOT/BOOTAA64.EFI"}, 24 << 20)
    cmd = ["qemu-system-aarch64", "-M", "virt,accel=tcg", "-cpu", "cortex-a72", "-m", "1024",
           "-bios", EFI, "-device", "virtio-gpu-pci", "-device", "qemu-xhci", "-device", "usb-kbd",
           "-display", "none", "-serial", "file:log", "-monitor", "stdio", "-net", "none",
           "-no-reboot", "-d", "in_asm", "-D", "trace", "-dfilter", "0xffff800000000000..0xffffffffffffffff"]
    for name in ("boot", "data"):
        cmd += ["-drive", f"if=none,id={name},file={name}.fat,format=raw,readonly=on",
                "-device", "virtio-blk-pci,drive=" + name]
    log, trace = folder / "log", folder / "trace"
    with subprocess.Popen(cmd, cwd=folder, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as vm:
        try:
            deadline = time.monotonic() + 75
            while vm.poll() is None and time.monotonic() < deadline:
                time.sleep(0.04)
                if not trace.exists() or not trace.stat().st_size:
                    continue
                with trace.open("rb") as f:
                    pc = start_pc(f.read(4 << 20), image[START:START+16])
                if pc:
                    break
            else:
                raise RuntimeError("start_kernel not observed")
            base = pc - START
            print("start_kernel", hex(pc), image[START:START+16].hex(), "base", hex(base))
            ops = ["stop", "info registers"]
            for name, (offset, length) in CHECKS.items():
                ops.append(f"memsave 0x{base+offset:x} {length} {name}")
            result = vm.communicate(("\n".join(ops + ["quit", ""])).encode(), timeout=10)[0]
            require(vm.returncode == 0, "QEMU monitor")
            for name, (offset, length) in CHECKS.items():
                saved = folder / name
                if not saved.exists():
                    print(result[-550:])
                    raise RuntimeError("missing live " + name)
                live = saved.read_bytes()
                print(name, live.hex() if name == "buildid" else live)
                require(live == image[offset:offset+length], "virtual memory differs: " + name)
        finally:
            if vm.poll() is None:
                vm.kill()
            if log.exists():
                data = log.read_bytes()
                print(data[-1150:])
    for text in (b"muyu: picker", b"timeout 15", b"muyu: start 0", b"boot: starting"):
        require(text in data, "unexpected boot path")
    print("PASS", version.decode(), "two read-only drives and three live markers")


if __name__ == "__main__":
    read_checked(Path("UniXNU.efi"), 677376,
                 "63988de791211f7ad4b8b0b7c6d712b6ab1a5c71c61761f7aa32c60730a2d39b")
    for name, digest, version in (("muyu-menu-ram.img", CONTROL, b"#M6"), ("reference.img", RAM05, b"#11")):
        with tempfile.TemporaryDirectory(dir="/tmp") as tmp:
            trial(Path(tmp), Path(name), digest, version)
