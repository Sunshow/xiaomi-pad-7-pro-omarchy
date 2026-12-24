# SPDX-License-Identifier: MIT
"""Replay the two synthetic buffers from simulate.py --m19 in a second VM.

Start at generic EDK II, without executing board firmware. The protected
pair is inert test data. The only code started by the menu is Linux #M19.
"""
from hashlib import sha256
from pathlib import Path
import subprocess
import sys
import tempfile

from handoff_m19 import observe, command, EFI
from pack import make_disk, verify_disk, DISK_SIZE, require
from pack_m19 import FAT, OFFSET, DTB, TRIAL, SIZE, KSIZE, IMAGE, checked

TREES = {"el1": "b05cd1746fa049a90e4da3bedb12e89ecda1d785183ed1b809d0d5b1de43288a",
         "el2": "3f6995628e4276ca8278618eb2d8929f56c5386cee8ced0578bab8f8f546c9c8"}
BASE = 0xc6000000
INPUTS = {"synthetic.dtb": (BASE, 366, "ae6090bf6c8a13c7a736f490b3fadc09fb33df975edaeb158db43b7305f4f9f9"),
          "synthetic.initrd": (BASE+0x200000, 22544384,
                               "07796f50e006ff441943694254d68498e6a0827ef7cd8721d8ff552825bccff3")}


def compare(vm, wd, expected):
    def read(addr, size):
        command(vm, "pmemsave", val=addr, size=size, filename="memory")
        return (wd / "memory").read_bytes()
    require(read(BASE+4096, 8) == (0x51454d5552535631).to_bytes(8, "little"), "allocation probes")
    for name, (addr, n, digest) in INPUTS.items():
        data = read(addr, n)
        print(name, len(data), sha256(data).hexdigest())
        require(data == expected[name], name + " changed in guest")
    print("PASS two rejected EFI allocation overlaps, tree, initrd and bootconfig intact at /init")


def run(wd, mode, out):
    require(mode in ("el1", "el2", "a710"), "mode")
    level = "el1" if mode == "el1" else "el2"
    boot = checked(Path("ram04-m19.img").read_bytes(), SIZE, TRIAL)
    panel = checked(Path("reserved.efi").read_bytes(), 680960,
                    "f93374ca35031247d79cb8b9066c4c721a0b0b12e02e6b620d00d6cc89affbac")
    menu = checked(Path("UniXNU.efi").read_bytes(), 676864,
                   "b5e061df1396015b137c2691321366634d8cc84ca629bb899496082c505b5408")
    require(panel.count(menu) == 1, "menu")
    fat = boot[FAT:FAT+DISK_SIZE]
    image = checked(fat[OFFSET:OFFSET+KSIZE], KSIZE, IMAGE)
    old = checked(Path("muyu.dtb").read_bytes(), 66634, DTB)
    dt = Path(f"preserve-{level}.dtb").read_bytes()
    require(sha256(dt).hexdigest() == TREES[level] and len(dt) < len(old), "test tree")
    require(image.count(old) == fat.count(image) == 1, "tree or kernel")
    (wd / "data.fat").write_bytes(fat.replace(image, image.replace(old, dt.ljust(len(old), b"\0"))))
    files = {"reserved.efi": "BOOT/BOOTAA64.EFI"}
    make_disk(wd / "boot.fat", files, 24 << 20)
    verify_disk(wd / "boot.fat", files)
    options = "virt,accel=tcg,acpi=on,gic-version=3,virtualization=" + ("off" if level == "el1" else "on")
    cpu = "cortex-a710" if mode == "a710" else "cortex-a72"
    args = ["qemu-system-aarch64", "-M", options, "-m", "3072", "-cpu", cpu,
            "-bios", EFI, "-display", "none", "-serial", "file:serial", "-monitor", "none",
            "-qmp", "stdio", "-net", "none", "-no-reboot", "-d", "in_asm", "-D", "trace",
            "-dfilter", "0xffff800000000000..0xffffffffffffffff"]
    expected = {}
    for name, (at, size, digest) in INPUTS.items():
        expected[name] = checked(Path(name).read_bytes(), size, digest)
        (wd / name).write_bytes(expected[name])
        args += ["-device", f"loader,file={name},addr={at:#x},force-raw=on"]
    for name in ("boot", "data"):
        args += ["-drive", f"if=none,id={name},file={name}.fat,format=raw,readonly=on",
                 "-device", "virtio-blk-pci,drive=" + name]
    with subprocess.Popen(args, text=True, cwd=wd, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as vm:
        try:
            observe(vm, wd, image, out, False)
            compare(vm, wd, expected)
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
