# SPDX-License-Identifier: GPL-2.0-only
"""Add value-free duplicate detail to observation only. Never feed either record to setup_boot_config()."""
from hashlib import sha256
from pathlib import Path

arm = "drivers/firmware/efi/libstub/arm64.c"
main = "init/main.c"
root = Path(__file__).resolve().parent
if not (Path("/.dockerenv").exists() and Path.cwd().name == "k28" and
        Path("/tmp") in Path.cwd().parents and Path("/input") in root.parents):
    raise SystemExit("disposable builder required")
for name, want in [
    ("arch/arm64/boot/Image", "df2baba2f257e841a999f239bf69c723428a3bde9d0b74fc90e12600d986b4ca"),
    (".config", "720e55ec23bd89d3597fb6a3927bbb5894f6853b2b5c448f2930b4771ffc41c4"),
    ("System.map", "b5bea23279cdcef1c7f056043126ef8f7725ea01eb110b88c857e41c5f6db22b"),
    ("init/Makefile", "9ac6259af6939478e3eabeef28d544078abd4babd0f1049ec11d0be6eb2c17e9"),
    (main, "1aa13c1bcf93e727fd0848f7d4b7b9d530f5777d8ec9433e7ce4487a6362c1a6"),
    (arm, "fa688282ecf941c974f02c1146c46c56890523ab8bfeb6132d42bcc2a428e8d3"),
    ("lib/bootconfig.c", "fc1bc31ce64e80fb81e82f49e5a4426c57521fa697488f01a8132d03113608af"),
    ("lib/Makefile", "fba5a0060e9b925f7c88fc698f3b45a8fa21d3f372dc1906a761ef5dddb44f20"),
    ("/input/stock.cpio.xz", "61147c75e87511d0e8e401798ef8fd4f3acf10c513833442411fcb3d5e8ffaba"),
    (root/"record_m28.h", "abd50dad392b913e0342607f4b99272de9eb92d3743490d9eed5827cdf22762c"),
    (root/"sources.h", "421cb1c2d7b3cef5de3b6821d22f8aca48ee8643a7814e1b111ee49fdce19238"),
]:
    if sha256(Path(name).read_bytes()).hexdigest() != want:
        raise ValueError(name)


def edit(name, before, after, count=1):
    path = Path(name)
    s = path.read_text()
    if s.count(before) != count:
        raise ValueError(before)
    path.write_text(s.replace(before, after))


if "# CONFIG_BOOT_CONFIG is not set\n" not in Path(".config").read_text():
    raise ValueError("requires disabled bootconfig")
edit("init/Makefile", "KBUILD_BUILD_VERSION := M26", "KBUILD_BUILD_VERSION := M28")
edit(main, 'pr_info("M26 ', 'pr_info("M28 ', 9)
for file in (main, arm):
    edit(file, "muyu_layout[134]", "muyu_layout[248]")
edit(main, "Word 24: length and command flags. 109 private words.",
     "Words 24..25: metadata. Two private 888-byte spans.")
anchor = "static void muyu_modes(u64 *a)"
edit(arm, anchor, (root/"sources.h").read_text()+"\n"+anchor)
edit(arm, 'node = fdt_path_offset(tree, "/chosen");',
     'a[25] = muyu_tree_sources(tree);\n\tnode = fdt_path_offset(tree, "/chosen");')
edit(arm, "a[24] = cmd_bits >> 16;",
     "a[24] = cmd_bits >> 16;\n\t\ta[25] |= (u64)muyu_cmd_sources(p, n-1) << 16;")
edit(arm, "u8 *buf = (u8 *)&a[25];", "u8 *buf = (u8 *)&a[26];")
edit(arm, "for (u32 i = 0; i < len; i++)\n\t\t\t\tbuf[i]",
     "for (u32 i = 0; i < len + 20; i++)\n\t\t\t\tbuf[i]")
edit(arm, "if (len == 865 && size == 22337604 &&\n\t\t    ((a[14] >> 16) & 31) == 31 &&\n\t\t    a[14] >> 32 == (2374U | 865U << 15 | 1U << 30)) {",
     "if (len == 865 && size == 22337604 &&\n\t\t    ((((a[14] >> 16) & 31) == 31 &&\n\t\t      a[14] >> 32 == (2374U | 865U << 15 | 1U << 30)) ||\n\t\t     (((a[14] >> 16) & 31) == 15 && a[14] >> 32 == 0))) {")
record = (root/"record_m28.h").read_text().replace("static int mc_", "static int __init mc_")
record = record.replace("static unsigned mc_", "static unsigned __init mc_")
record = record.replace("static unsigned __init mc_trial(", "static unsigned __maybe_unused mc_trial(")
start = "static void __init muyu_parse_report(void)"
body = Path(main).read_text()
edit(main, body[body.index(start):body.index("static void __init muyu_map_report(void)")], record+r'''
static void __init muyu_parse_report(void)
{
	u64 *a = muyu_layout;
	const u8 *src = (const u8 *)&a[26];
	u8 *tmp = (u8 *)&a[137];
	u32 parsed = 0, cmd = a[24] & 63, pair = 0, trial = 0xff, detail = 0;
	u32 sources = (u32)a[25], shape = 0;

	if (a[24] >> 32 == MC_CFG && (a[14] & 0xffff) == 0x2103) {
		parsed = muyu_summary((const char *)src, MC_CFG);
		for (u32 i = 0; i < MC_CFG; i++) {
			u8 c = src[i];

			if (!c) shape |= 1;
			else if (c == '\r') shape |= 2;
			else if (c == ',') shape |= 4;
			else if (c == '#') shape |= 8;
			else if (c == ';' || c == '{' || c == '}') shape |= 16;
			else if (c == '"' || c == '\'') shape |= 32;
			else if (!mc_name(c) && !mc_space(c) && c != '\n' && c != '.' &&
				 c != '/' && c != ':' && c != '@' && c != '=') shape |= 64;
		}
		trial = mc_trial_detail(src, MC_TOTAL, tmp, MC_TOTAL, &detail);
		if (trial == MC_OK && parsed == 0x19a11)
			pair = muyu_summary((const char *)tmp, MC_CFG);
	}
	memzero_explicit(&a[24], 224 * sizeof(u64));
	pr_info("M28 XBC=%05x cmdextra=%02x\n", parsed, cmd);
	pr_info("M28 tree=%04x line=%04x shape=%02x trial=%02x dup=%06x copy=%05x\n",
		sources & 0xffff, sources >> 16, shape, trial, detail, pair);
}

''')
