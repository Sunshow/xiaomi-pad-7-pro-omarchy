# SPDX-License-Identifier: GPL-2.0-only
"""Apply after overlay_m10.py and olddefconfig, in the disposable build only."""
from pathlib import Path
import hashlib

pins = {
    "arch/arm64/kernel/head.S": "3598a7b73e74c25c3bc496c734f45c2bf2e2d6a730f9a98f6f22b624ea77c528",
    "arch/arm64/kernel/image-vars.h": "ea0e0672ea509f66ae060c505a3a8a8a6def122991f70c8b50814f69945608f3",
    "arch/arm64/kernel/setup.c": "f8f6f92f66316b529c7d06652ca18f0aaf293fd759de9fea8e92abeba721b9b5",
    "drivers/firmware/efi/libstub/arm64.c": "de4e99a49b0c9f8f3828ba2a901fbd87dde3f41e57c4e653eb12e5102cb312bc",
    "drivers/firmware/efi/libstub/kaslr.c": "496d3a934e60b6b380d64fc259ae2f6cb1c9391089296feb18ac12356faa258c",
    "init/main.c": "48892e4de055c0c2c5db806c0dad5044f4df572ff2288f41f5992d609d489ee7",
    "init/Makefile": "8f37b4b2d08aa14236dd6a78449059a83858e79e18da0ef5129d8d416f8991ba",
    "drivers/firmware/efi/earlycon.c": "740a5d86d1b5edd404a942ee479e2c920e3ec4d0dc16905d65f485a93252ac3a",
    ".config": "50b946210116af86ba937e430a99f26c36a07ba39e92396f493be87d73f358f1",
    "/input/stock.cpio.xz": "61147c75e87511d0e8e401798ef8fd4f3acf10c513833442411fcb3d5e8ffaba",
}
if Path(__file__).resolve().parent != Path("/input") or not Path("/.dockerenv").exists():
    raise SystemExit("isolated copy required")
for name, digest in pins.items():
    if hashlib.sha256(Path(name).read_bytes()).hexdigest() != digest:
        raise SystemExit(f"unexpected input: {name}")


def replace(file, before, after):
    path = Path(file)
    source = path.read_text()
    if source.count(before) != 1:
        raise SystemExit(f"unexpected occurrence count: {before}")
    path.write_text(source.replace(before, after))


# Keep the EFI allocator and seed selection. Enforce the arm64 Image
# alignment on both the randomized and the fallback allocation paths.
replace("drivers/firmware/efi/libstub/kaslr.c",
        "u64 min_kimg_align = efi_get_kimg_min_align();",
        "u64 min_kimg_align = MIN_KIMG_ALIGN;")
replace("arch/arm64/kernel/image-vars.h",
        "PROVIDE(__efistub_primary_entry\t\t= primary_entry);",
        "PROVIDE(__efistub_primary_entry\t\t= primary_entry);\n"
        "PROVIDE(__efistub_muyu_enter_native\t= muyu_enter_native);")
arm = "drivers/firmware/efi/libstub/arm64.c"
replace(arm, '#include <asm/image.h>', '#include <asm/image.h>\n#include <asm/sections.h>')
replace(arm, "void __noreturn efi_enter_kernel(",
        """asmlinkage void __noreturn muyu_enter_native(unsigned long image,
		unsigned long image_size, unsigned long entry,
		unsigned long fdt, unsigned long fdt_size);

void __noreturn efi_enter_kernel(""")
replace(arm, """	void (* __noreturn enter_kernel)(u64, u64, u64, u64);

	enter_kernel = (void *)entrypoint + primary_entry_offset();
	enter_kernel(fdt_addr, 0, 0, 0);""",
        """	muyu_enter_native(entrypoint, _edata - _text,
			  entrypoint + primary_entry_offset(), fdt_addr, fdt_size);""")

with Path("arch/arm64/kernel/head.S").open("a") as out:
    out.write(r"""
/*
 * Native handoff adapted from Linux v6.1 arch/arm64/kernel/efi-entry.S
 * https://github.com/torvalds/linux/blob/v6.1/arch/arm64/kernel/efi-entry.S
 * Copyright (C) 2013, 2014 Red Hat, Inc.
 * Author: Mark Salter <msalter@redhat.com>
 * GPL-2.0-only
 *
 * The muyu kernel uses its built-in tree and cannot consume EFI discovery
 * metadata. Enter via the arm64 boot protocol after ExitBootServices.
 * x0: relocated Image, x1: copied bytes, x2: primary_entry,
 * x3: EFI stub's FDT, x4: FDT length. No stack access after this point.
 */
	__INIT
SYM_CODE_START(muyu_enter_native)
	msr	daifset, #0xf
	mov	x19, x2
	mov	x20, x3
	mov	x21, x4
	add	x1, x0, x1
	bl	dcache_clean_poc
	mov	x0, x20
	add	x1, x20, x21
	bl	dcache_clean_poc
	// This routine can be executing from a different copy of the Image.
	adr	x0, 0f
	adr	x1, 3f
	bl	dcache_clean_poc
0:
	dsb	sy
	ic	ialluis
	dsb	sy
	isb
	mrs	x0, CurrentEL
	cmp	x0, #CurrentEL_EL2
	b.ne	1f
	mrs	x0, sctlr_el2
	bic	x0, x0, #1 << 0
	bic	x0, x0, #1 << 2
	pre_disable_mmu_workaround
	msr	sctlr_el2, x0
	isb
	b	2f
1:
	mrs	x0, sctlr_el1
	bic	x0, x0, #1 << 0
	bic	x0, x0, #1 << 2
	pre_disable_mmu_workaround
	msr	sctlr_el1, x0
	isb
2:
	mov	x0, x20
	mov	x1, xzr
	mov	x2, xzr
	mov	x3, xzr
	br	x19
3:
SYM_CODE_END(muyu_enter_native)
""")
for name in ("init/main.c", "init/Makefile", "drivers/firmware/efi/earlycon.c"):
    path = Path(name)
    path.write_text(path.read_text().replace("M10", "M11"))
