# SPDX-License-Identifier: GPL-2.0-only
"""Diagnostic #M13 after #M11. Restore the original cpio at build time."""
from pathlib import Path
import hashlib

pins = {
    "init/main.c": "6837f5b8ce6dc56dc35253294f237abd5a972b2ffc3e5102e93bf1f88baf5ce9",
    "init/Makefile": "003ad1fedd26c8de1408a794c72e6e051084644f0d6921f8176979f36294eaa0",
    "drivers/firmware/efi/earlycon.c": "dd7d2bc5d38b6ae617ea6a8e824a0e876fa700ffeb064fc61d4a33b1e512ac1e",
    "drivers/irqchip/irq-gic-v3.c": "8e2a7ce97bf52a1ade7a7ce89d75399b03aa2c96a4101710605434fb83b60dad",
    "drivers/irqchip/irq-gic-v3-its.c": "2542a55cac599b190071ca6236b572127b8cf2441b67b19ae050c048652dc66b",
    "arch/arm64/kernel/smp.c": "874bc626114f472a568dc23e4cc71cfd96b775569c84d034e78ed5920c03eb12",
    "/input/stock.cpio.xz": "61147c75e87511d0e8e401798ef8fd4f3acf10c513833442411fcb3d5e8ffaba",
    ".config": "50b946210116af86ba937e430a99f26c36a07ba39e92396f493be87d73f358f1",
}
if Path(__file__).resolve().parent != Path("/input") or not Path("/.dockerenv").exists():
    raise SystemExit("isolated copy required")
for name, digest in pins.items():
    if hashlib.sha256(Path(name).read_bytes()).hexdigest() != digest:
        raise SystemExit(f"unexpected input: {name}")


def change(file, before, after):
    p = Path(file)
    src = p.read_text()
    if src.count(before) != 1:
        raise SystemExit("not unique: " + before)
    p.write_text(src.replace(before, after))


efi = "drivers/firmware/efi/earlycon.c"
for name in ("init/main.c", "init/Makefile", efi):
    path = Path(name)
    path.write_text(path.read_text().replace("M11", "M13"))

# The legacy console serializes these writes. Restrict mapping to 8 rows
# (100 KiB), as early_memremap cannot map a whole panel in one request.
tag = r"""
static bool muyu_panel(const struct screen_info *si)
{
	return fb_base == 0xe3940000 && si->lfb_width == 3200 &&
		si->lfb_height == 2136 && si->lfb_linelength == 12800 &&
		si->lfb_depth == 32 && font->width == 16 && font->height == 32;
}

static void muyu_stage(const char *s, size_t n, const struct screen_info *si)
{
	unsigned int k, x, y, dy;
	const unsigned char *data = font->data;
	u32 *dst;

	if (!muyu_panel(si))
		return;
	for (k = 0; k + 7 <= n; ++k) {
		if (memcmp(s + k, "M13 ", 4) || s[k+4] < 'A' || s[k+4] > 'Z' ||
		    s[k+5] < '0' || s[k+5] > '9' || s[k+6] != ' ')
			continue;
		for (y = 0; y < 32; ++y) {
			dst = efi_earlycon_map(y * 8 * 12800, 8 * 12800);
			if (!dst)
				return;
			for (dy = 0; dy < 8; ++dy) {
				for (x = 0; x < 256; ++x) {
					unsigned int c = (u8)s[k + 4 + (x / 128)];
					u8 bits = data[c * 64 + y * 2 + ((x / 64) & 1)];

					dst[dy * 3200 + x] = bits & (0x80 >> ((x / 8) & 7)) ?
						0x00ffcc33 : 0x0012110e;
				}
			}
			efi_earlycon_unmap(dst, 8 * 12800);
		}
		wmb();
		return;
	}
}

"""
change(efi, "static void\nefi_earlycon_write(",
       tag + "static void\nefi_earlycon_write(")
change(efi, "\twhile (num) {",
       "\tmuyu_stage(str, num, si);\n\twhile (num) {")
change(efi, "\t\t\tefi_y -= font->height;\n\t\t\tefi_earlycon_scroll_up(si);",
       """			if (muyu_panel(si))
				efi_y = 256;
			else {
				efi_y -= font->height;
				efi_earlycon_scroll_up(si);
			}""")
change(efi, "\tdevice->con->write = efi_earlycon_write;",
       """	if (muyu_panel(si))
		efi_y = 256;
	device->con->write = efi_earlycon_write;""")
change("drivers/irqchip/irq-gic-v3.c",
       "\t\tits_init(handle, &gic_data.rdists, gic_data.domain, dist_prio_irq);\n\t\tits_cpu_init();",
       r'''		pr_warn("M13 I0 before ITS\n");
		its_init(handle, &gic_data.rdists, gic_data.domain, dist_prio_irq);
		pr_warn("M13 I3 ITS returned\n");
		its_cpu_init();
		pr_warn("M13 I4 CPU local ITS returned\n");''')
change("drivers/irqchip/irq-gic-v3-its.c", "\terr = allocate_lpi_tables();",
       r'''	pr_warn("M13 I1 before LPI tables\n");
	err = allocate_lpi_tables();
	pr_warn("M13 I2 LPI tables returned %d\n", err);''')
change("arch/arm64/kernel/smp.c", "\tret = boot_secondary(cpu, idle);",
       r'''	if (system_state == SYSTEM_SCHEDULING)
		pr_warn("M13 P%u starting CPU\n", cpu);
	ret = boot_secondary(cpu, idle);
	if (system_state == SYSTEM_SCHEDULING)
		pr_warn("M13 R%u boot request returned %d\n", cpu, ret);''')
