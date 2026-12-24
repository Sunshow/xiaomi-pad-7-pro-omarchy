# SPDX-License-Identifier: MIT
"""Generic virt only. Read and start virtual Linux, never open the companion GKI in EFI."""
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess
import sys

from handoff_m21 import observe, EFI
from pack import DISK_SIZE, make_disk, verify_disk, require
from pack_m21 import DTB, IMAGE, KSIZE, checked

VECTORS = {
    "el1": (40255465, "2c8005cc66f7941c58edd81c0ab547b3fee31b0daabd05e222b58dab261d33b7",
            "0x26c8936e", "0x13524420"),
    "el2": (40255475, "cff58547c23f978bce9e6436c713aff2255ca6ef8d193d4d45081e4a1f74f76d",
            "0xdea59b8d", "0x845aa8ae"),
}


def probe(wd, level):
    s = checked(Path("probe.c").read_bytes(), Path("probe.c").stat().st_size,
                "3f3dc74654d5a3fd025b3cbeae9fb2445ff8fd2a2f6e94bf8683770a66325de1").decode()
    start = s.index("    EFI_STATUS status = load(self, root,")
    stop = s.index("    status = load(self, root,", start)
    s = s[:start]+"    EFI_STATUS "+s[stop:].lstrip()
    s = s.replace("gki = NULL, ", "")
    s = s.replace("    bs = st->BootServices;", '''    static const CHAR16 tag[] = L"Ubuntu distribution of EDK II";
    if (!st->FirmwareVendor) return EFI_UNSUPPORTED;
    for (UINTN i = 0; i < sizeof(tag)/sizeof(*tag); i++)
        if (tag[i] != st->FirmwareVendor[i]) return EFI_UNSUPPORTED;
    bs = st->BootServices;''')
    n, _, before, after = VECTORS[level]
    s = s.replace("40268675", str(n)).replace("0x8c7ff016", before).replace("0xc54146ee", after)
    # Release the compressed input and workspace before loading the PE image.
    s = s.replace('    note("lab: decompressed', '''    bs->FreePool(input);
    input = NULL;
    bs->FreePool(scratch);
    scratch = NULL;
    note("lab: decompressed''')
    require("GKI" not in s and "gki" not in s and s.count("StartImage(") == 1 and
            s.count("load(self, root,") == 1 and "StartImage(linux_image," in s, "only Linux")
    (wd/"linux.c").write_text(s)
    inc = "/project/Mu_Basecore/MdePkg/Include"
    subprocess.run(["clang", "--target=aarch64-windows-msvc", "-Oz", "-Wall", "-Wextra", "-Werror",
                    "-ffreestanding", "-fno-builtin", "-fshort-wchar", "-I"+inc, "-I"+inc+"/AArch64",
                    "-c", "linux.c", "-o", "linux.obj"], cwd=wd, check=True)
    subprocess.run(["lld-link", "/machine:arm64", "/subsystem:efi_application", "/entry:Probe",
                    "/timestamp:0", "/nodefaultlib", "/out:linux.efi", "linux.obj"], cwd=wd, check=True)


def run(wd, mode, out):
    level = "el1" if mode == "el1" else "el2"
    probe(wd, level)
    image = checked(Path("Image").read_bytes(), KSIZE, IMAGE)
    record = checked(Path("report21.bin").read_bytes(), 192,
                     "e156b6c9066b49892a038c44712378f70ae7f3ea6c19ec0805aad00c925bd712")
    checked(Path("reserved.efi").read_bytes(), 680960,
            "7a35d7c099e69ddfe54c32280bfcc29c5217ed25f1a2c024178c9cd5b90bab6f")
    boot = {"reserved.efi": "BOOT/BOOTAA64.EFI"}
    make_disk(wd/"boot.fat", boot, 24 << 20)
    verify_disk(wd/"boot.fat", boot)
    n, digest, _, _ = VECTORS[level]
    linux = "linux-"+level+".z"
    checked(Path(linux).read_bytes(), n, digest)
    checked(Path("GKI.z").read_bytes(), 14774505,
            "94fea6eba8152804c2ab93f7fbec44e0d81ea23198b8f1f95b679f0024f14130")
    checked(Path("muyu.dtb").read_bytes(), 66634, DTB)
    require(sha256(Path("unixnu.toml").read_bytes()).hexdigest() ==
            "aa3894dfe41f168154576a1e70591b2f689ea052772e4449bba95ef6905019ac", "config")
    files = {"unixnu.toml": "UniXNU/unixnu.toml", "muyu.dtb": "muyu/muyu.dtb",
             str(wd/"linux.efi"): "muyu/Image", linux: "muyu/Linux.z", "GKI.z": "muyu/GKI.z"}
    make_disk(wd/"data.fat", files, DISK_SIZE)
    verify_disk(wd/"data.fat", files)
    listing = subprocess.check_output(["mdir", "-i", wd/"data.fat", "::/EFI/muyu"]).decode()
    print(listing.splitlines()[-2])
    options = "virt,accel=tcg,acpi=on,gic-version=3,virtualization=" + ("on" if level == "el2" else "off")
    cpu = "cortex-a710" if mode == "a710" else "cortex-a72"
    cmd = ["qemu-system-aarch64", "-M", options, "-m", "3072", "-cpu", cpu,
           "-bios", EFI, "-display", "none", "-serial", "file:serial", "-monitor", "none",
           "-qmp", "stdio", "-net", "none", "-no-reboot", "-d", "in_asm", "-D", "trace",
           "-dfilter", "0xffff800000000000..0xffffffffffffffff"]
    for name, at, length, pin in [
        ("synthetic-tree", 0xb68b0000, 0xef5cb, "4074df5e8896e7552f10462f6ae6641be4da1a86f670cb2d93bf48ffc8a023fe"),
        ("synthetic-ramdisk", 0xb6ab1000, 0x154d844, "d00f5f7bc62d5aede1e7a6f72bc72b8ffb37684fb19e6f70f81a3c15a8ffba1a")]:
        (wd/name).write_bytes(checked(Path(name).read_bytes(), length, pin))
        cmd += ["-device", f"loader,file={name},addr={at:#x},force-raw=on"]
    for name in ("boot", "data"):
        cmd += ["-drive", f"if=none,id={name},file={name}.fat,format=raw,readonly=on",
                "-device", "virtio-blk-pci,drive="+name]
    with subprocess.Popen(cmd, text=True, cwd=wd, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as vm:
        try:
            observe(vm, wd, image, out, mode, True, record)
            serial = (wd/"serial").read_bytes()
            for msg in (b"lab: started", b"lab: decompressed and CRC checked", b"lab: starting Omarchy only"):
                require(serial.count(msg) == 1, str(msg))
            print("PASS Linux-only decompression and launch, companion file dormant")
        finally:
            if vm.poll() is None:
                vm.terminate()
            vm.wait(timeout=10)
            if (wd/"serial").exists():
                (out/"serial.log").write_bytes((wd/"serial").read_bytes())


if __name__ == "__main__":
    mode, dest = sys.argv[1:]
    require(mode in ("el1", "el2", "a710"), "mode")
    out = Path(dest)
    out.mkdir()
    with TemporaryDirectory() as tmp:
        run(Path(tmp), mode, out)
