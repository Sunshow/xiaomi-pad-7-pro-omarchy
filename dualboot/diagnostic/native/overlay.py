"""#M8. Apply once in the isolated ARM64 #11 build copy only."""
# SPDX-License-Identifier: MIT
from pathlib import Path
import hashlib

src = Path(__file__).resolve().parent
arch = Path("arch/arm64/kernel")
lib = Path("drivers/firmware/efi/libstub")
pins = {
    lib / "fdt.c": "588908441645d942faf0fa4fa3cb587252f008c0af9e56ef96761e643feda595",
    arch / "head.S": "3598a7b73e74c25c3bc496c734f45c2bf2e2d6a730f9a98f6f22b624ea77c528",
    arch / "image-vars.h": "ea0e0672ea509f66ae060c505a3a8a8a6def122991f70c8b50814f69945608f3",
    arch / "setup.c": "f8f6f92f66316b529c7d06652ca18f0aaf293fd759de9fea8e92abeba721b9b5",
    Path("init/Makefile"): "411333a4cd6ffb4f4a18f25ea0988b5e5f2dc59b51397d2e423c434d6df9f9f1",
    Path(".config"): "720e55ec23bd89d3597fb6a3927bbb5894f6853b2b5c448f2930b4771ffc41c4",
    Path("arch/arm64/boot/Image"): "6dfe762033e2ccacd2885ceb7b2604d420bf991814d63a0d829826e58cc26935",
    Path("/input/stock.cpio.xz"): "61147c75e87511d0e8e401798ef8fd4f3acf10c513833442411fcb3d5e8ffaba",
}
if src != Path("/input") or not Path("/.dockerenv").exists():
    raise SystemExit("isolated copy required")
for path, digest in pins.items():
    if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
        raise SystemExit(f"input changed: {path}")


def replace(path, *pairs):
    data = path.read_text()
    for old, new in pairs:
        if data.count(old) != 1:
            raise ValueError((path, old))
        data = data.replace(old, new)
    path.write_text(data)


for folder in (lib, arch):
    with (folder / "muyu-digits.h").open("x") as f:
        f.write((src / "digits.h").read_text())
replace(arch / "image-vars.h",
        ("PROVIDE(__efistub_primary_entry", "PROVIDE(__efistub_muyu_ticket = muyu_ticket);\n"
         "PROVIDE(__efistub_primary_entry"))
replace(lib / "fdt.c",
        ("struct exit_boot_struct {", '#include <asm/sections.h>\n' +
         (src / "efi.inc").read_text() + "\nstruct exit_boot_struct {"),
        ("\tstatus = efi_exit_boot_services(", "\tpanel_before_exit();\n\tstatus = efi_exit_boot_services("),
        ("\tefi_enter_kernel(kernel_addr,", "\tpanel_after_exit(kernel_addr);\n\tefi_enter_kernel(kernel_addr,"))
# x0..x3 are saved before the first call. x19..x21 are callee-saved.
# No hook runs with the MMU off. The end of the identity map in x0 is only
# consumed by the MMU-off path. The native boot ABI and target stay unchanged.
replace(arch / "head.S",
        ("\tbl\tpreserve_boot_args\n", "\tbl\tpreserve_boot_args\n"
         "\tcbz\tx19, .Lmuyu_skip6\n\tmov\tw0, #6\n\tbl\t__efistub_muyu_native\n.Lmuyu_skip6:\n"),
        ("0:\tadrp\tx0, __idmap_text_start",
         "0:\tmov\tw0, #7\n\tbl\t__efistub_muyu_native\n\tadrp\tx0, __idmap_text_start"))
replace(arch / "setup.c",
        ("extern char __muyu_dtb_start[];", (src / "mapped.inc").read_text() +
         "\nextern char __muyu_dtb_start[];"),
        ("\tearly_ioremap_init();", "\tearly_ioremap_init();\n\tmuyu_mapped(8);"),
        ("\tpaging_init();", "\tpaging_init();\n\tmuyu_mapped(9);"))
with Path("init/Makefile").open("a") as f:
    f.write("\ninclude/generated/utsversion.h: KBUILD_BUILD_VERSION := M8\n"
            "include/generated/utsversion.h: KBUILD_BUILD_TIMESTAMP := Tue Dec 22 06:52:38 UTC 2026\n")
