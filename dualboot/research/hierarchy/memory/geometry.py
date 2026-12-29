# SPDX-License-Identifier: MIT
"""Isolated QEMU virt only. No block devices, USB, or Android userspace."""
import json
from hashlib import sha256
from pathlib import Path
import struct
import subprocess
import time
from tempfile import TemporaryDirectory

PINS = {
    "geometry.json": "51e94b8f36cd499a6e4956735e1d717c8ea78688ca4a2eba09b110c6717db12e",
    "guest.cc": "f95033a46aded2c212a39da6446401fc1158424b6f19aaffe31a35f280042d89",
    "diskless.py": "8953db37a4bd5b4290de7faefc992a11405c3f228645a763a2af3805c641d0c5",
    "gki.raw": "276924ebf7ce7594dadb2fea9bae554ec8ebd9447b67d091c99840c0da80ecd1",
    "/usr/bin/qemu-system-aarch64": "819ec1020c52a5a951f22d3c9ef5bdddef7c0dd61c589dc0fc8edb2ba311bbb2",
    "/usr/bin/fdtput": "bd712844d309ce60557a024ce5781a5e83c7291e7fc9e34df94740a32295637f",
    "/usr/bin/dtc": "4f744b47eb388b472d449b4366678aa96ea3ee40d2747280aa6570d9572aec9c",
    "/usr/bin/lz4": "81182486af7f01a69c2b704ce974ee843952eaa344fa75503c92e80bd9eed419",
    "/usr/bin/g++": "9a03d440b5bab3db91104ff5d687f69c1d2035d350689e743bc679d8b2136407",
}
B, A, LENGTH = 0xb6ab1000, 0xb8000000, 22337604


def check(ok, message):
    if not ok:
        raise ValueError(message)


def prepare():
    check(Path.cwd().name == "stage26" and Path.cwd().parent.name == "test30" and
          Path("/.dockerenv").is_file() and Path("/tmp") in Path.cwd().parents, "isolation")
    for file, digest in PINS.items():
        check(sha256(Path(file).read_bytes()).hexdigest() == digest, file)
    guest = Path("guest.cc").read_text()
    for old, new in [
        ("assert(regular || recovery || path.empty());",
         """const bool fallback = path == "/first_stage_ramdisk/fstab.default";
    assert(regular || recovery || path.empty() || fallback);
    std::string property;
    assert(fs_mgr_get_boot_config("fstab_suffix", &property) && property == "default");"""),
        ("regular ? 'Q' : (recovery ? 'R' : '-')", "regular ? 'Q' : (fallback ? 'D' : (recovery ? 'R' : '-'))"),
    ]:
        check(guest.count(old) == 1, old)
        guest = guest.replace(old, new)
    Path("test30.cc").write_text(guest)
    subprocess.run(["/usr/bin/g++", "-std=c++17", "-Os", "-Wall", "-Wextra", "-Werror", "-static",
                    "-s", "test30.cc", "-o", "lab-init"], check=True)


def archives(paths):
    import diskless
    rows = [(p, 0o40755, b"", 0, 0) for p in [
        "lib", "lib/modules", "first_stage_ramdisk", "system", "system/bin", "sbin"]]
    rows += [(p, 0o100400, b"", 0, 0) for p in ["lib/modules/modules.load",
             "lib/modules/modules.load.recovery"] + ["first_stage_ramdisk/fstab." + s for s in paths]]
    data = (diskless.inputs() + diskless.archive(rows)).ljust(LENGTH - 885, b"\0")
    lines = ["hardware=qcom", "memcg=1", "usbcontroller=lab", "load_modules_parallel=true",
             "vendor.qspa=true", "hypervisor.protected_vm.supported=false", "slot_suffix=_b",
             "bootdevice=1d84000.ufshc", "boot_devices=soc/1d84000.ufshc", "force_normal_boot=0"]
    lines += [f"lab{i}=1" for i in range(8)] + ["hardware.sku=lab", "fstab_suffix=default"]
    lines += [f"other{i}=1" for i in range(9)]
    cfg = "".join(f"androidboot.{line}\n" for line in lines).encode().ljust(864, b"\n") + bytes(1)
    check(len(lines) == 29 and len(cfg) == 865 and cfg.count(b"_b\n") == 1, "config")
    result = []
    for value in (cfg, cfg.replace(b"_b\n", b"_a\n")):
        result.append(data + value + struct.pack("<II", 865, sum(value)) + b"#BOOTCONFIG\n")
    check(all(len(rd) == LENGTH for rd in result), "diskless fixture length")
    return result


def machine(mem):
    return ["/usr/bin/qemu-system-aarch64", "-machine", "virt,accel=tcg,gic-version=3,virtualization=off",
            "-cpu", "cortex-a710", "-smp", "1", "-m", str(mem), "-no-reboot", "-nodefaults",
            "-display", "none", "-serial", "file:serial", "-monitor", "none", "-net", "none",
            "-kernel", str(Path("gki.raw").resolve())]


def run(path, slot="a", protected=True, files=("qcom",), mem=5120, ceiling=0, shadows=False):
    a = machine(mem)
    with TemporaryDirectory() as wd:
        root = Path(wd)
        def put(node, name, *values):
            subprocess.run(["/usr/bin/fdtput", "-p", "-t", "x", "virt.dtb", node, name,
                            *(f"{v:x}" for v in values)], cwd=root, check=True)
        def cells(value):
            return (value >> 32, value & 0xffffffff)
        dump = a[:]
        dump[2] += ",dumpdtb=virt.dtb"
        subprocess.run(dump, cwd=root, check=True, stderr=subprocess.PIPE, timeout=8)
        put("/reserved-memory", "#address-cells", 2)
        put("/reserved-memory", "#size-cells", 2)
        put("/reserved-memory", "ranges")
        check(slot in ("a", "b") and not (slot == "b" and protected), "live initrd cannot be no-map")
        if ceiling:
            check(0xba200000 <= ceiling < 0x100000000, "pressure range")
            put("/reserved-memory/pressure", "reg", *cells(ceiling), *cells(0x100000000-ceiling))
            put("/reserved-memory/pressure", "no-map")
        if shadows:
            for label, base, size in [("kernel-shadow", 0xb2000000, 0x22d0000),
                                      ("tree-shadow", 0xba000000, 0x200000)]:
                put("/reserved-memory/"+label, "reg", *cells(base), *cells(size))
                put("/reserved-memory/"+label, "no-map")
        if protected:
            put("/reserved-memory/original@b6000000", "reg", 0, 0xb6000000, 0, 0x2000000)
            put("/reserved-memory/original@b6000000", "no-map")
        for i, (size, align, base, length, nomap, reuse, cma) in enumerate(
                json.loads(Path("geometry.json").read_text())):
            name = f"/reserved-memory/test{i:02d}"
            put(name, "size", *cells(size))
            if align > 1:
                put(name, "alignment", *cells(align))
            put(name, "alloc-ranges", *cells(base), *cells(length))
            if nomap:
                put(name, "no-map")
            if reuse:
                put(name, "reusable")
                subprocess.run(["/usr/bin/fdtput", "-t", "s", "virt.dtb", name, "compatible",
                                "shared-dma-pool"], cwd=root, check=True)
            if cma:
                put(name, "linux,cma-default")
        target = A if slot == "a" else B
        put("/chosen", "linux,initrd-start", *cells(target))
        put("/chosen", "linux,initrd-end", *cells(target+LENGTH))
        extra = "console=ttyAMA0 earlycon=pl011,0x09000000 loglevel=7 init=/init bootconfig lab.pad="
        a += ["-dtb", "virt.dtb", "-append", extra.ljust(1436, "z")]
        for addr, name, rd in zip((B, A), ("b.rd", "a.rd"), archives(files)):
            (root/name).write_bytes(rd)
            a += ["-device", f"loader,file={name},addr={addr:#x},force-raw=on"]
        serial = root/"serial"
        with subprocess.Popen(a, cwd=root, stdin=subprocess.DEVNULL, stderr=subprocess.PIPE) as vm:
            try:
                end = time.monotonic()+20
                while time.monotonic() < end and vm.poll() is None:
                    if serial.exists() and any(msg in serial.read_bytes() for msg in (
                            b"MUYU-LAB", b"Kernel panic", b"Assertion")):
                        break
                    time.sleep(.1)
            finally:
                if vm.poll() is None:
                    vm.terminate()
                _, err = vm.communicate(timeout=5)
                check(vm.returncode == 0, err[:256])
        log = serial.read_bytes().replace(b"\r", b"")
        path.write_bytes(log)
        return log


if __name__ == "__main__":
    prepare()
    log = run(Path("first.log"))
    check(b"MUYU-LAB" in log, "test init did not run")
