# SPDX-License-Identifier: MIT
"""Build the emulated screen and synthetic Android entry, never a boot partition."""
from hashlib import sha256
from pathlib import Path
import subprocess


PINS = {
    "virtual_panel.c": "79f10991416bb24b8b5dd7d17343cb81acc9a11795fd1f973b871fb4a9f6a349",
    "pack.py": "7b87efb05ab31fc90be369af495de9146710689f85ef8a852a4cf7e2d354e41e",
    "virt-el2.dtb": "ee72f13146de889051ded925a73206361f4882664fccfbc89522349aa594dda4",
    "probe.c": "3f3dc74654d5a3fd025b3cbeae9fb2445ff8fd2a2f6e94bf8683770a66325de1",
    "lab.c": "79f1c354971ff539a8f96d1869df113089458ed73837613aed7b64ec02ea8d93",
    "diskless.py": "8953db37a4bd5b4290de7faefc992a11405c3f228645a763a2af3805c641d0c5",
    "lab-init": "f44d2654cddfebf0d7285d7ac8f444ecd659ad83eae5135c524834ab4b0e884f",
    "GKI.z": "94fea6eba8152804c2ab93f7fbec44e0d81ea23198b8f1f95b679f0024f14130",
    "loader-el2.efi": "1ff1812a43c742624270524739a8da90db561365bf831682b4efc36a609c3d3c",
    "UniXNU.efi": "fab8fce572d260667305c98c6e78e98aa0a806fa70727038cd4fdc87f71a586e",
    "lab.toml": "481c1d35b0bfa344ff6f3d29f3f09668d507a5479a673223b0e00dff098c654d",
    "verify_handoff.py": "b814171d8aad60fc98081de4cbbed6c49eb9126cef5af626a143d0c2b91e755b",
    "marker.py": "25a3953f7dafe853c511d66bf2855a6b180130a7afdf1947ff540ff19705a38a",
    "/usr/share/qemu-efi-aarch64/QEMU_EFI.fd": "d2d1228a664adbaed2148c2661e30c930af9bf09f03b6d5aa2a8bbc9cb5cab43",
    "Image": "e31e23fbce46f9c3841ffeeb180313751f2a111119d88b4d8581069972e1be41",
}


def check(pins):
    if not (Path("/.dockerenv").is_file() and Path.cwd().name == "dual" and
            Path("/tmp") in Path.cwd().parents):
        raise ValueError("QEMU build directory required")
    for name, expected in pins.items():
        p = Path(name)
        if not p.is_file() or p.is_symlink() or sha256(p.read_bytes()).hexdigest() != expected:
            raise ValueError(name)


def compile_app(name, entry):
    inc = "/project/Mu_Basecore/MdePkg/Include"
    subprocess.run(["clang", "--target=aarch64-windows-msvc", "-Oz", "-Wall", "-Wextra", "-Werror",
                    "-ffreestanding", "-fno-builtin", "-fshort-wchar", "-I"+inc, "-I"+inc+"/AArch64",
                    "-c", name+".c", "-o", name+".obj"], check=True)
    subprocess.run(["lld-link", "/machine:arm64", "/subsystem:efi_application", "/entry:"+entry,
                    "/timestamp:0", "/nodefaultlib", "/out:"+name+".efi", name+".obj"], check=True)
    out = Path(name+".efi").read_bytes()
    print(name, len(out), sha256(out).hexdigest())


if __name__ == "__main__":
    check(PINS)
    from diskless import inputs, archive
    import struct
    Path("virt.dtb").write_bytes(Path("virt-el2.dtb").read_bytes())
    # Leave both private archives out. The two artificial LZ4 streams are
    # shorter than the real ones. Place them at the same *starts*, with zero
    # fill to the measured boundaries. No tablet data is included.
    vendor = archive([("lab-vendor", 0o100400, b"diskless\n", 0, 0)])
    data = inputs()
    if not data.startswith(vendor) or not 0 < len(data)-len(vendor) < 2307770:
        raise ValueError("synthetic archives")
    cfg = b'androidboot.hardware = "muyu-lab"\nandroidboot.slot_suffix = "_a"\n'.ljust(865, b"\n")
    footer = cfg + struct.pack("<II", len(cfg), sum(cfg)) + b"#BOOTCONFIG\n"
    Path("initrd").write_bytes(data + footer)
    code = Path("probe.c").read_text().split("EFI_STATUS EFIAPI Probe(")[0]
    lab = Path("lab.c").read_text()
    lab = lab.replace("UINTN n = (UINTN)lab_end - (UINTN)lab_rd;", """
    UINTN supplied = (UINTN)lab_end - (UINTN)lab_rd;
    UINTN n = 22337604, first = %d;
    if (supplied != %d) return EFI_BAD_BUFFER_SIZE;""" % (len(vendor), len(data)+885))
    lab = lab.replace("bs->CopyMem(dest, lab_rd, n);", """
    bs->SetMem(dest, n, 0);
    bs->CopyMem(dest, lab_rd, first);
    bs->CopyMem((UINT8 *)dest + 20026575, lab_rd + first, supplied-first-885);
    bs->CopyMem((UINT8 *)dest + n-885, lab_rd + supplied-885, 885);""")
    if lab.count("bs->CopyMem(") != 3 or lab.count("UINTN supplied") != 1:
        raise ValueError("unexpected loader")
    Path("synthetic.c").write_text(code + lab)
    compile_app("synthetic", "Lab")
    compile_app("virtual_panel", "Panel")
