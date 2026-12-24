# SPDX-License-Identifier: GPL-2.0-only
"""Parse a diagnostic-only copy. Do not enable CONFIG_BOOT_CONFIG."""
from hashlib import sha256
from pathlib import Path

arm = "drivers/firmware/efi/libstub/arm64.c"
main = "init/main.c"
if not (Path("/.dockerenv").exists() and Path.cwd().name == "k26" and
        Path("/tmp") in Path.cwd().parents and Path("/input") in Path(__file__).resolve().parents):
    raise SystemExit("disposable builder required")
for name, want in [
    ("arch/arm64/boot/Image", "d45cb722890abff5602ea54d4bcb6693f1493a91a3bb0de7598aa1dd2f5f800b"),
    (".config", "720e55ec23bd89d3597fb6a3927bbb5894f6853b2b5c448f2930b4771ffc41c4"),
    ("System.map", "2c5616e3594c56280d420e36643f71f6bd05e5501dda38d1509d5fc5c291bde0"),
    ("init/Makefile", "60a09a5c17dcc12a4b9ed47dace50efcbcd15220f685ecbce1007ade2923c9bb"),
    (main, "c3e65fd838bc43b4dc0f79fb0c92dd2c3f4e837f931d833891230acf38b52af1"),
    (arm, "08f5f560075ff60cd2a140d6c857769d2d44724ddb96a9993f369d98e4ac781b"),
    ("lib/bootconfig.c", "3beca22f4786e2352d7f89b0b644a324f62dcaf653f9b0d66df5bca093cd40b4"),
    ("lib/Makefile", "e215d8d6847c72bb0a7208a3759ee5e2d3fcb7d46a3c9bdc69338fabcfa95851"),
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


if "# CONFIG_BOOT_CONFIG is not set\n" not in Path(".config").read_text():
    raise ValueError("requires disabled bootconfig")
edit("init/Makefile", "KBUILD_BUILD_VERSION := M25", "KBUILD_BUILD_VERSION := M26")
edit(main, 'pr_info("M25 ', 'pr_info("M26 ', 8)
# The EFI loader still checks and supplies only the first 24 words. The rest
# belongs exclusively to the measured kernel image, covered by its CRC.
for file in (main, arm):
    edit(file, "muyu_layout[24]", "muyu_layout[134]")
edit(main, "/* Only ranges, counts and flags. No tree properties or initrd contents. */",
     "/* First 24 words: flags. Word 24: length and command flags. 109 private words. */")
edit("lib/Makefile", "obj-$(CONFIG_BOOT_CONFIG) += bootconfig.o", "obj-y += bootconfig.o")
edit("lib/bootconfig.c", "static int __init bootconfig_optin(",
     "#ifdef CONFIG_BOOT_CONFIG\nstatic int __init bootconfig_optin(")
edit("lib/bootconfig.c", "#endif\t/* __KERNEL__ */", "#endif\n#endif\t/* __KERNEL__ */")
edit("lib/bootconfig.c", "\tmemblock_free(addr, size);",
     "\tif (addr) {\n\t\tmemzero_explicit(addr, size);\n\t\tmemblock_free(addr, size);\n\t}")
# Avoid copies of unrecognized layouts. The caller has already verified
# both CRCs, the EFI reservation, and the full trailer checksum.
edit(arm, '\t\t} else if (MODE_KEY("root")) {', '''			if (!cfg) {
				if (MODE_KEY("init"))
					mask |= MODE_VALUE("/init") ? 1U << 16 : 1U << 17;
				else
					mask |= MODE_VALUE("/init") ? 1U << 18 : 1U << 19;
			}
		} else if (!cfg && MODE_KEY("bootconfig")) {
			mask |= 1U << 20;
		} else if (!cfg && MODE_KEY("--")) {
			mask |= 1U << 21;
		} else if (MODE_KEY("root")) {''')
edit(arm, '\t\tcmd_bits = mode_flags(p, n-1, 0);', '''		cmd_bits = mode_flags(p, n-1, 0);
		a[24] = cmd_bits >> 16;
		cmd_bits &= 0xffff;''')
edit(arm, '\t\t\tcfg_bits = mode_flags(rd + size - 20 - len, len, 1);', '''			cfg_bits = mode_flags(rd + size - 20 - len, len, 1);
		if (len == 865 && size == 22337604 &&
		    ((a[14] >> 16) & 31) == 31 &&
		    a[14] >> 32 == (2374U | 865U << 15 | 1U << 30)) {
			u8 *buf = (u8 *)&a[25];

			for (u32 i = 0; i < len; i++)
				buf[i] = rd[size - 20 - len + i];
			a[24] |= (u64)len << 32;
		}''')
anchor = "static void __init muyu_map_report(void)"
extra = Path(__file__).with_name("summary.h").read_text() + r'''
static void __init muyu_parse_report(void)
{
	u64 *a = muyu_layout;
	u32 parsed = 0, cmd = a[24] & 63;

	if (a[24] >> 32 == 865 && (a[14] & 0xffff) == 0x2103)
		parsed = muyu_summary((const char *)&a[25], 865);
	memzero_explicit(&a[24], 110 * sizeof(u64));
	pr_info("M26 XBC=%05x cmdextra=%02x\n", parsed, cmd);
}

'''
edit(main, anchor, extra+anchor)
edit(main, "\tsetup_boot_config();", "\tmuyu_parse_report();\n\tsetup_boot_config();")
