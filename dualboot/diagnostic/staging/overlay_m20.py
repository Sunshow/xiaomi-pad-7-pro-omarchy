# SPDX-License-Identifier: GPL-2.0-only
"""Record pre-copy geometry and the final EFI map on an isolated #M19 copy."""
import hashlib
from pathlib import Path

pins = {
    "arch/arm64/boot/Image": "50331f1e0f4c5e4e0ec2bcaedad0c2ce0b51dbc79d1b5dde6846cf90ef30d3a2",
    ".config": "720e55ec23bd89d3597fb6a3927bbb5894f6853b2b5c448f2930b4771ffc41c4",
    "System.map": "8d52fe0209483f29f92360e85e5fb2a8c6712ff78484a3399ff05509234f33a3",
    "/input/stock.cpio.xz": "61147c75e87511d0e8e401798ef8fd4f3acf10c513833442411fcb3d5e8ffaba",
    "arch/arm64/boot/dts/qcom/sm8635-xiaomi-muyu.dtb": "66357910795f5b142fe307973620b1255ec213249c2a5c42b32c845c1de6d466",
    "init/main.c": "e59c5c7479705c6f30b69a80d3573d96b5ee8130fa62d4327fe65e90705ad5a1",
    "init/Makefile": "76b4cab51efd73222e16c0a0d0514d576c430f046085d3120bdc4bdddade8ca1",
    "arch/arm64/kernel/image-vars.h": "8abdbadb7c4c778256861cfd38ff8591673bf3b64ef09130424096b1380ef11d",
    "drivers/firmware/efi/libstub/fdt.c": "588908441645d942faf0fa4fa3cb587252f008c0af9e56ef96761e643feda595",
    "drivers/firmware/efi/libstub/arm64.c": "41fa53bf2493a5b7b3fc52717d46f402daa4c505a08a60af572f350875edeca8",
}
if (not Path("/.dockerenv").exists() or Path.cwd().name != "k20" or
        Path("/tmp") not in Path.cwd().parents or Path("/input") not in Path(__file__).resolve().parents):
    raise SystemExit("isolated builder required")
for name, digest in pins.items():
    if hashlib.sha256(Path(name).read_bytes()).hexdigest() != digest:
        raise SystemExit("unexpected input " + name)


def change(name, before, after):
    path = Path(name)
    s = path.read_text()
    if s.count(before) != 1:
        raise SystemExit("unexpected context " + name + " " + before)
    path.write_text(s.replace(before, after))


change("init/Makefile", "KBUILD_BUILD_VERSION := M19", "KBUILD_BUILD_VERSION := M20")
change("arch/arm64/kernel/image-vars.h", "PROVIDE(__efistub__text",
       "PROVIDE(__efistub_muyu_layout = muyu_layout);\nPROVIDE(__efistub__text")
main = "init/main.c"
marker = "asmlinkage __visible __init __no_sanitize_address __noreturn __no_stack_protector"
change(main, marker, r'''/* Only ranges, counts and flags. No tree properties or initrd contents. */
u64 muyu_layout[24] __initdata __aligned(64) = { 0x303259554d55594dULL };

static void __init muyu_map_report(void)
{
	const u64 *a = muyu_layout;

	pr_info("M20 DT=%llx+%llx RD=%llx+%llx status=%016llx flags=%llx\n",
		a[1], a[2], a[3], a[4], a[5], a[6]);
	pr_info("M20 dynamic=%llu memreserve=%llu refs=%llu/%llu/%llu span=%llx from=%llx mark=%llx\n",
		a[7], a[8], a[9], a[10], a[11], a[12], a[13], a[15]);
	pr_info("M20 EFI count=%llu types=%llx first=%llx+%llx reserved=%llx checked=%llx\n",
		a[16], a[17], a[18], a[19], a[20], a[21]);
	pr_info("M20 Linux src=%llx dst=%llx\n", a[22], a[23]);
}

''' + marker)
change(main, '\tpr_notice("%s", linux_banner);',
       '\tpr_notice("%s", linux_banner);\n\tmuyu_map_report();')

fdt = "drivers/firmware/efi/libstub/fdt.c"
needle = "static efi_status_t exit_boot_func("
change(fdt, needle, r'''/* No allocation or firmware calls. Observe only the accepted final map. */
u64 muyu_final[6];

static void muyu_bounds(struct efi_boot_memmap *map)
{
	const u64 lo = 0xc6000000ULL, hi = 0xc8000000ULL;
	unsigned long off;

	if (map->desc_size < sizeof(efi_memory_desc_t) ||
	    !map->map_size || map->map_size > map->buff_size ||
	    map->map_size % map->desc_size)
		return;
	for (off = 0; off < map->map_size; off += map->desc_size) {
		const efi_memory_desc_t *d = (void *)map->map + off;
		u64 base = d->phys_addr, end;

		if (!d->num_pages || d->num_pages > ((U64_MAX - base) >> 12))
			return;
		end = base + (d->num_pages << 12);
		if (base >= hi || end <= lo)
			continue;
		if (!muyu_final[0]) {
			muyu_final[2] = base;
			muyu_final[3] = end - base;
		}
		muyu_final[0]++;
		muyu_final[1] |= 1ULL << (d->type < 63 ? d->type : 63);
		if (d->type == EFI_RESERVED_TYPE)
			muyu_final[4] += min(end, hi) - max(base, lo);
	}
	muyu_final[5] = 0x45464920;
}

''' + needle)
change(fdt, "\t\tefi_set_virtual_address_map_t *svam;",
       "\t\tefi_set_virtual_address_map_t *svam;\n\n\t\tmuyu_bounds(priv.boot_memmap);")
arm = "drivers/firmware/efi/libstub/arm64.c"
change(arm, "void __noreturn efi_enter_kernel(",
       "extern u64 muyu_final[6], muyu_layout[24];\n\nvoid __noreturn efi_enter_kernel(")
change(arm, "\tmuyu_enter_native(entrypoint,", r'''	unsigned long off = (unsigned long)muyu_layout - (unsigned long)_text;
	u64 *a;

	if (off >= (unsigned long)__inittext_end - (unsigned long)_text &&
	    off <= (unsigned long)_edata - (unsigned long)_text - sizeof(muyu_layout) &&
	    entrypoint <= ULONG_MAX - off - sizeof(muyu_layout)) {
		a = (u64 *)(entrypoint + off);
		if (READ_ONCE(a[0]) == 0x303259554d55594dULL) {
			for (int i = 0; i < 6; i++)
				a[16+i] = muyu_final[i];
			a[22] = (unsigned long)_text;
			a[23] = entrypoint;
		}
	}
	muyu_enter_native(entrypoint,''')
