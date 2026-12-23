"""Apply #M7 checkpoints to a disposable copy of the exact #11 kernel only."""
# SPDX-License-Identifier: MIT
from pathlib import Path
import hashlib

here = Path(__file__).resolve().parent
lib = Path("drivers/firmware/efi/libstub")
expected = {
    "efi-stub-entry.c": "307c2f03a93b4bc2d917c8f302298828609c37056d831d8ab1ddf7445b10468c",
    "efi-stub.c": "222122485d8d45d4bf793c1728ce19a3b3f177e252808e165305e4fc4dcaf328",
    "fdt.c": "588908441645d942faf0fa4fa3cb587252f008c0af9e56ef96761e643feda595",
    "efistub.h": "22108536485db41d0017ab211aa7ff05b78faf1cd8665acf35004b70333e2f61",
}
if not Path("/input/stock.cpio.xz").is_file() or not (Path.cwd() / ".config").is_file():
    raise SystemExit("Use the isolated build copy")
for p, sha in [(lib / f, value) for f, value in expected.items()] + [
        (Path("init/Makefile"), "411333a4cd6ffb4f4a18f25ea0988b5e5f2dc59b51397d2e423c434d6df9f9f1"),
        (Path("/input/stock.cpio.xz"), "61147c75e87511d0e8e401798ef8fd4f3acf10c513833442411fcb3d5e8ffaba")]:
    if hashlib.sha256(p.read_bytes()).hexdigest() != sha:
        raise SystemExit(f"Unexpected input: {p}")


def update(name, *edits):
    path = lib / name
    data = path.read_text()
    for key, replacement in edits:
        if data.count(key) != 1:
            raise ValueError(key)
        data = data.replace(key, replacement)
    path.write_text(data)


with (lib / "muyu-display.h").open("x") as out:
    out.write((here / "display.h").read_text())
update("efistub.h", ("efi_status_t efi_stub_common(", "void muyu_checkpoint(unsigned int step);\n\nefi_status_t efi_stub_common("))
update("efi-stub-entry.c",
       ('#include "efistub.h"', '#include "efistub.h"\n' + (here / "checkpoint.inc").read_text()),
       ("\tstatus = efi_handle_cmdline(", "\tmuyu_checkpoint(1);\n\tstatus = efi_handle_cmdline("),
       ("\tkernel_image_offset =", "\tmuyu_checkpoint(2);\n\tkernel_image_offset ="))
update("efi-stub.c", ("\tdpy = setup_primary_display();", "\tdpy = setup_primary_display();\n\tmuyu_checkpoint(3);"))
update("fdt.c",
       ("\tstatus = efi_exit_boot_services(", "\tmuyu_checkpoint(4);\n\tstatus = efi_exit_boot_services("),
       ("\tefi_enter_kernel(kernel_addr,", "\tmuyu_checkpoint(5);\n\tefi_enter_kernel(kernel_addr,"))
with Path("init/Makefile").open("a") as out:
    out.write("\ninclude/generated/utsversion.h: KBUILD_BUILD_VERSION := M7\n"
              "include/generated/utsversion.h: KBUILD_BUILD_TIMESTAMP := Tue Dec 22 06:52:38 UTC 2026\n")
