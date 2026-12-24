# SPDX-License-Identifier: GPL-2.0-only
"""#M19: apply the #M11 EFI handoff alone to a disposable copy of #11."""
from pathlib import Path
import hashlib

pins = {
    ".config": "720e55ec23bd89d3597fb6a3927bbb5894f6853b2b5c448f2930b4771ffc41c4",
    "arch/arm64/boot/Image": "6dfe762033e2ccacd2885ceb7b2604d420bf991814d63a0d829826e58cc26935",
    "arch/arm64/kernel/entry-common.c": "b4c469c7ff946122e4b5565138a13d97a5a7a34a1b7964d844ce58c78ad0b22f",
    "arch/arm64/kernel/head.S": "3598a7b73e74c25c3bc496c734f45c2bf2e2d6a730f9a98f6f22b624ea77c528",
    "arch/arm64/kernel/image-vars.h": "ea0e0672ea509f66ae060c505a3a8a8a6def122991f70c8b50814f69945608f3",
    "arch/arm64/kernel/setup.c": "f8f6f92f66316b529c7d06652ca18f0aaf293fd759de9fea8e92abeba721b9b5",
    "arch/arm64/kernel/smp.c": "874bc626114f472a568dc23e4cc71cfd96b775569c84d034e78ed5920c03eb12",
    "drivers/firmware/efi/earlycon.c": "fcaef38febd01bc6680426ef23656e84fa4b6e26b8a9d05f3ef2d36964fdbb7f",
    "drivers/firmware/efi/libstub/arm64.c": "de4e99a49b0c9f8f3828ba2a901fbd87dde3f41e57c4e653eb12e5102cb312bc",
    "drivers/firmware/efi/libstub/kaslr.c": "496d3a934e60b6b380d64fc259ae2f6cb1c9391089296feb18ac12356faa258c",
    "drivers/irqchip/irq-gic-v3-its.c": "2542a55cac599b190071ca6236b572127b8cf2441b67b19ae050c048652dc66b",
    "drivers/irqchip/irq-gic-v3.c": "8e2a7ce97bf52a1ade7a7ce89d75399b03aa2c96a4101710605434fb83b60dad",
    "fs/kernfs/dir.c": "b2b7957315ded72322890702dd91a386a02e7eddab4836545c1b1caa9ac6b24f",
    "init/Makefile": "411333a4cd6ffb4f4a18f25ea0988b5e5f2dc59b51397d2e423c434d6df9f9f1",
    "init/main.c": "e59c5c7479705c6f30b69a80d3573d96b5ee8130fa62d4327fe65e90705ad5a1",
    "/input/stock.cpio.xz": "61147c75e87511d0e8e401798ef8fd4f3acf10c513833442411fcb3d5e8ffaba",
    "arch/arm64/boot/dts/qcom/sm8635-xiaomi-muyu.dtb": "66357910795f5b142fe307973620b1255ec213249c2a5c42b32c845c1de6d466",
}
if (not Path("/.dockerenv").exists() or Path.cwd().name != "k19" or
        Path("/tmp") not in Path.cwd().parents or
        Path("/input") not in Path(__file__).resolve().parents):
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

# Leave the production config, initramfs, early console and /init intact.
with Path("init/Makefile").open("a") as out:
    out.write("\ninclude/generated/utsversion.h: KBUILD_BUILD_VERSION := M19\n"
              "include/generated/utsversion.h: KBUILD_BUILD_TIMESTAMP := Tue Dec 22 06:52:38 UTC 2026\n")
