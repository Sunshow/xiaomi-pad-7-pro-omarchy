# SPDX-License-Identifier: MIT
"""Run the hash-pinned, unmodified GKI on virt with two wholly synthetic archives."""
from hashlib import sha256
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import time

KERNEL = "276924ebf7ce7594dadb2fea9bae554ec8ebd9447b67d091c99840c0da80ecd1"
BASE = Path(__file__).resolve().parent


def archive(rows):
    data = bytearray()
    for ino, (name, mode, contents, major, minor) in enumerate(rows + [
            ("TRAILER!!!", 0, b"", 0, 0)], start=1):
        name = name.encode() + b"\0"
        fields = (ino, mode, 0, 0, 1, 0, len(contents), 0, 0, major, minor, len(name), 0)
        data += b"070701" + "".join(f"{v:08x}" for v in fields).encode() + name
        data += bytes(-len(data) % 4)
        data += contents
        data += bytes(-len(data) % 4)
    data += bytes(-len(data) % 512)
    return subprocess.run(["lz4", "-l", "-c"], input=data, stdout=subprocess.PIPE,
                          check=True, timeout=10).stdout


def inputs():
    vend = archive([("lab-vendor", 0o100400, b"diskless\n", 0, 0)])
    generic = archive([("dev", 0o40755, b"", 0, 0), ("proc", 0o40555, b"", 0, 0),
                       ("dev/console", 0o20600, b"", 5, 1),
                       ("init", 0o100755, (BASE / "lab-init").read_bytes(), 0, 0)])
    return vend + generic


def ramdisk(data, suffix, *, normal=False, gap=0, pad=0):
    cfg = b"androidboot.hardware = \"muyu-lab\"\n"
    if suffix:
        cfg += b'androidboot.slot_suffix = "_' + suffix.encode() + b'"\n'
    if normal:
        cfg += b'androidboot.force_normal_boot = "1"\n'
    return data + bytes(gap) + cfg + struct.pack("<II", len(cfg), sum(cfg)) + b"#BOOTCONFIG\n" + bytes(pad)


def run(root, kernel, rd, *, cpu="cortex-a72", el=1, extra=""):
    (root / "initrd").write_bytes(rd)
    machine = "virt,accel=tcg,gic-version=3,virtualization=" + ("on" if el == 2 else "off")
    args = ["qemu-system-aarch64", "-machine", machine, "-cpu", cpu, "-smp", "1",
            "-m", "1024", "-no-reboot", "-nodefaults", "-display", "none",
            "-serial", "file:serial", "-monitor", "none", "-net", "none",
            "-kernel", str(kernel), "-initrd", "initrd", "-append",
            "console=ttyAMA0 earlycon=pl011,0x09000000 loglevel=7 " + extra]
    serial = root / "serial"
    with subprocess.Popen(args, cwd=root, stdin=subprocess.DEVNULL, stderr=subprocess.PIPE) as vm:
        try:
            end = time.monotonic() + 22
            while time.monotonic() < end and vm.poll() is None:
                if serial.exists():
                    buf = serial.read_bytes()
                    if b"MUYU-LAB" in buf or b"Kernel panic" in buf:
                        time.sleep(.1)
                        break
                time.sleep(.1)
        finally:
            if vm.poll() is None:
                vm.terminate()
            _, err = vm.communicate(timeout=4)
            if vm.returncode:
                print(err.decode()[:500])
    return serial.read_bytes().replace(b"\r", b"") if serial.exists() else b""


def check_kernel():
    src = BASE / "gki.raw"
    if not src.is_file() or src.is_symlink() or src.stat().st_size != 35817984:
        raise ValueError("regular local GKI required")
    if sha256(src.read_bytes()).hexdigest() != KERNEL:
        raise ValueError("kernel mismatch")
    return src

def matrix(out):
    kernel = check_kernel()
    data = inputs()
    out.mkdir()
    cases = [
        ("a", "a", False, 0, 0, 1, "", (1, 0, 0, 0, 0)),
        ("b", "b", False, 1143, 0, 1, "", (0, 1, 0, 0, 0)),
        ("a-el2", "a", True, 1143, 0, 2, "", (1, 0, 0, 0, 1)),
        ("a-pad", "a", False, 3, 3, 1, "", (1, 0, 0, 0, 0)),
        ("cmd", "", False, 0, 0, 1, "androidboot.slot_suffix=_b", (0, 0, 0, 1, 0)),
        ("none", "", False, 0, 0, 1, "", (0, 0, 0, 0, 0)),
        ("conflict", "a", False, 0, 0, 1, "androidboot.slot_suffix=_b", (1, 0, 0, 1, 0)),
        ("a710", "a", False, 1143, 0, 2, "", (1, 0, 0, 0, 0)),
    ]
    for name, suffix, normal, gap, pad, el, arg, bits in cases:
        with tempfile.TemporaryDirectory() as wd:
            r = run(Path(wd), kernel, ramdisk(data, suffix, normal=normal, gap=gap, pad=pad),
                    cpu="cortex-a710" if name == "a710" else "cortex-a72", el=el, extra=arg)
            (out / (name+".log")).write_bytes(r)
            expected = ("MUYU-LAB cfgA=%d cfgB=%d cmdA=%d cmdB=%d normal=%d vendor=1" % bits).encode()
            for token in (b"Linux version 6.1.75-android14", b"Load bootconfig:", b"Run /init", expected):
                if r.count(token) != 1:
                    raise ValueError((name, token))
            if b"Kernel panic" in r or b"Initramfs unpacking failed" in r:
                raise ValueError(name)
            print("PASS", name, expected.decode())


if __name__ == "__main__":
    matrix(Path(sys.argv[1]))
