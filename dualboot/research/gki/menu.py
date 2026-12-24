# SPDX-License-Identifier: MIT
"""Private, ephemeral, read-only virt FAT volumes. Never create a tablet image."""
import hashlib
from pathlib import Path
import subprocess
import sys
import tempfile
import time

from diskless import BASE, inputs, ramdisk

BIOS = Path("/usr/share/qemu-efi-aarch64/QEMU_EFI.fd")
PINS = {
    BIOS: "d2d1228a664adbaed2148c2661e30c930af9bf09f03b6d5aa2a8bbc9cb5cab43",
    "pack.py": "7b87efb05ab31fc90be369af495de9146710689f85ef8a852a4cf7e2d354e41e",
    "GKI.z": "94fea6eba8152804c2ab93f7fbec44e0d81ea23198b8f1f95b679f0024f14130",
    "probe.c": "3f3dc74654d5a3fd025b3cbeae9fb2445ff8fd2a2f6e94bf8683770a66325de1",
    "panel.efi": "63ef7cbbc81b5321cc02f66d031b76b197b6de1d847a60b3b0bec32d3612f68c",
    "unixnu.toml": "aa3894dfe41f168154576a1e70591b2f689ea052772e4449bba95ef6905019ac",
    "virt-el1.dtb": "f9cd16afe2d3541ba00038ba7d306d6d29cfab034203db4956f7a2027c88a8ba",
    "virt-el2.dtb": "ee72f13146de889051ded925a73206361f4882664fccfbc89522349aa594dda4",
}


def boot(wd, name):
    for f, digest in PINS.items():
        src = BASE / f
        if not src.is_file() or src.is_symlink() or hashlib.sha256(src.read_bytes()).hexdigest() != digest:
            raise ValueError(f)
    from pack import make_disk, verify_disk, require, DISK_SIZE
    require(BASE == Path.cwd() and Path("/.dockerenv").exists(), "isolated test directory")
    require(name in ("a", "b", "a710", "bad"), "case")
    level = 1 if name in ("a", "bad") else 2
    suffix = "b" if name == "b" else "a"
    tree = f"virt-el{level}.dtb"
    (wd/"virt.dtb").write_bytes(Path(tree).read_bytes())
    (wd/"initrd").write_bytes(ramdisk(inputs(), suffix, gap=1143))
    code = Path("probe.c").read_text().split("EFI_STATUS EFIAPI Probe(")[0]
    (wd/"lab.c").write_text(code + Path("lab.c").read_text())
    inc = "/project/Mu_Basecore/MdePkg/Include"
    subprocess.run(["clang", "--target=aarch64-windows-msvc", "-Oz", "-Wall", "-Wextra", "-Werror",
                    "-ffreestanding", "-fno-builtin", "-fshort-wchar", "-I"+inc, "-I"+inc+"/AArch64",
                    "-c", "lab.c", "-o", "lab.obj"], cwd=wd, check=True)
    subprocess.run(["lld-link", "/machine:arm64", "/subsystem:efi_application", "/entry:Lab",
                    "/timestamp:0", "/nodefaultlib", "/out:lab.efi", "lab.obj"], cwd=wd, check=True)
    child = bytearray(Path("GKI.z").read_bytes())
    if name == "bad":
        child[-1] ^= 1
    (wd/"gki.z").write_bytes(child)
    for fname, size, files in [
        ("boot", 24 << 20, {"panel.efi": "BOOT/BOOTAA64.EFI"}),
        ("data", DISK_SIZE, {"unixnu.toml": "UniXNU/unixnu.toml", tree: "muyu/muyu.dtb",
                            str(wd/"lab.efi"): "muyu/Image", str(wd/"gki.z"): "muyu/GKI.z"})]:
        make_disk(wd/(fname+".fat"), files, size)
        verify_disk(wd/(fname+".fat"), files)
    machine = "virt,accel=tcg,acpi=on,gic-version=3,virtualization=" + ("on" if level == 2 else "off")
    cpu = "cortex-a710" if name == "a710" else "cortex-a72"
    cmd = ["qemu-system-aarch64", "-M", machine, "-m", "3072", "-cpu", cpu, "-bios", str(BIOS),
           "-display", "none", "-serial", "file:serial", "-monitor", "none", "-net", "none", "-no-reboot"]
    for disk in ("boot", "data"):
        cmd += ["-drive", f"if=none,id={disk},file={disk}.fat,format=raw,readonly=on",
                "-device", "virtio-blk-pci,drive="+disk]
    with subprocess.Popen(cmd, stdin=subprocess.DEVNULL, cwd=wd) as vm:
        try:
            end = time.monotonic()+47
            while vm.poll() is None and time.monotonic() < end:
                if (wd/"serial").exists():
                    log = (wd/"serial").read_bytes()
                    if any(tag in log for tag in [b"MUYU-LAB", b"Kernel panic", b"vm: unexpected return",
                                                  b"lab: packed data rejected"]):
                        time.sleep(.5)
                        break
                time.sleep(.15)
        finally:
            if vm.poll() is None:
                vm.terminate()
            vm.wait(timeout=5)
    log = (wd/"serial").read_bytes().replace(b"\r", b"")
    with Path("menu-"+name+".log").open("xb") as f:
        f.write(log)
    order = [b"picker 3200x2136 timeout 15", b"muyu: start 0", b"boot: starting", b"vm: begin GKI test"]
    if name == "bad":
        order.append(b"lab: packed data rejected")
        require(b"vm: start GKI" not in log and b"MUYU-LAB" not in log, "unexpected launch")
    else:
        order += [b"lab: decompressed and CRC checked", b"vm: start GKI", b"vm: synthetic initrd supplied",
                  b"Linux version 6.1.75-android14", b"Load bootconfig:", b"Run /init as init process",
                  ("MUYU-LAB cfgA=%d cfgB=%d cmdA=0 cmdB=0 normal=0 vendor=1" %
                   (suffix == "a", suffix == "b")).encode()]
    last = -1
    for item in order:
        require(log.count(item) == 1 and log.index(item) > last, str(item))
        last = log.index(item)
    require(not any(v in log for v in [b"Kernel panic", b"vm: unexpected return", b"Initramfs unpacking failed"]),
            "unexpected guest result")
    print("PASS", name, order[-1].decode())


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        boot(Path(tmp), sys.argv[1])
