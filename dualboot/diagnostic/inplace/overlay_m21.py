# SPDX-License-Identifier: GPL-2.0-only
"""Add post-EFI integrity measurements to an isolated copy of #M20."""
from hashlib import sha256
from pathlib import Path

root = Path("/input")
stub = "drivers/firmware/efi/libstub/"
main, arm, fdt = "init/main.c", stub + "arm64.c", stub + "fdt.c"
if (not Path("/.dockerenv").exists() or Path.cwd().name != "k21" or
        Path("/tmp") not in Path.cwd().parents or root not in Path(__file__).resolve().parents):
    raise SystemExit("isolated builder required")
for name, want in [
    ("arch/arm64/boot/Image", "fd28ef0e000d1b2818da4d85a60480735df747be806b08f2261c48243a29b286"),
    (".config", "720e55ec23bd89d3597fb6a3927bbb5894f6853b2b5c448f2930b4771ffc41c4"),
    ("System.map", "363d9039f4c1c7e512999cdd4d166d6a7fbf6f32d22a19e98524575044ccc667"),
    ("init/Makefile", "da6329999a72fd2cc111801c87abe1e7145755e7ba4b62ffbecc11f625669aa0"),
    (main, "b7b943b511b27fda1f93e7187591037c28eb22813dca80e6fa349eefd973975f"),
    (arm, "115d43495eb979f4aba16d9cb126225a22bb8f742892536b18c350498d721bbd"),
    (fdt, "d87a9f628a5ef7f8714892721dd2100813999ccb230dc287436ec442a488a90a"),
    ("/input/stock.cpio.xz", "61147c75e87511d0e8e401798ef8fd4f3acf10c513833442411fcb3d5e8ffaba"),
]:
    if sha256(Path(name).read_bytes()).hexdigest() != want:
        raise ValueError(name)


def edit(name, pattern, replacement, count=1):
    path = Path(name)
    s = path.read_text()
    if s.count(pattern) != count:
        raise ValueError(pattern)
    path.write_text(s.replace(pattern, replacement))


edit("init/Makefile", "KBUILD_BUILD_VERSION := M20", "KBUILD_BUILD_VERSION := M21")
for p in [main, arm]:
    edit(p, "0x303259554d55594dULL", "0x313259554d55594dULL")
edit(main, 'pr_info("M20 ', 'pr_info("M21 ', 4)
edit(main, 'refs=%llu/%llu/%llu', 'cells=%llx/%llx/%llx')
edit(main, 'a[22], a[23]);', r'''a[22], a[23]);
	pr_info("M21 in-place checked=%u DT=%u RD=%u\n",
		(unsigned int)(a[14] == 0x2101 || a[14] == 0x2102 ||
			       a[14] == 0x2103 || a[14] == 0x2100),
		(unsigned int)(a[14] == 0x2101 || a[14] == 0x2103),
		(unsigned int)(a[14] == 0x2102 || a[14] == 0x2103));''')
edit(fdt, "lo = 0xc6000000ULL, hi = 0xc8000000ULL", "lo = 0xb6000000ULL, hi = 0xb8000000ULL")
edit(fdt, "if (!muyu_final[0]) {", """if (d->attribute & (EFI_MEMORY_RP | EFI_MEMORY_RUNTIME))
			return;
		if (!muyu_final[0]) {""")
edit(fdt, "muyu_final[5] = 0x45464920;", "muyu_final[5] = 0x45464921;")
declaration = "extern u64 muyu_final[6], muyu_layout[24];"
header = Path(__file__).with_name("measure.h").read_text()
edit(arm, declaration, declaration + "\n\n" + header + r'''
/* Only re-read the original buffers when the final map covers the window. */
static u64 muyu_compare(const u64 *a)
{
	u64 result = 0x2100;

	if (a[15] != 0x4d3231 || a[16] != 1 || a[17] != 1 ||
	    a[18] != 0xb6000000ULL || a[19] != 0x02000000 ||
	    a[20] != 0x02000000 || a[21] != 0x45464921 || !muyu_valid_pair(a))
		return 0;
	if (muyu_crc(a[1], a[2]) == (u32)a[14])
		result |= 1;
	if (muyu_crc(a[3], a[4]) == (u32)(a[14] >> 32))
		result |= 2;
	return result;
}
''')
edit(arm, "a[23] = entrypoint;", "a[23] = entrypoint;\n\t\t\ta[14] = muyu_compare(a);")
