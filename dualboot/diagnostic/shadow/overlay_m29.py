# SPDX-License-Identifier: GPL-2.0-only
"""Observe XBC and the final map in a fresh copy of k28. No Android handoff."""
from hashlib import sha256
from pathlib import Path

root = Path(__file__).resolve().parent
if not (Path("/.dockerenv").is_file() and Path.cwd().name == "k29" and
        Path("/tmp") in Path.cwd().parents and root == Path.cwd().parent / "src"):
    raise ValueError("use a fresh disposable directory")
arm = "drivers/firmware/efi/libstub/arm64.c"
fdt = "drivers/firmware/efi/libstub/fdt.c"
main = "init/main.c"
for file, digest in [
    (arm, "0ce943a22c389a32b1e0b3513a0e912c45758304224acfb27353aeab7fc24933"),
    (fdt, "4e603e9346da647da227da8ce6beb1f527cb68f557f5139096841a8fa9be6d8c"),
    (main, "68211b3a9a0c6318c323fcb0c6e7f71fc5c1127a52c2ea15746a4c9da81cc66f"),
    ("init/Makefile", "cfc5084f040ff7217b4a49dd979378d673dc712872dd15df6873e2e201ecb984"),
    ("lib/bootconfig.c", "fc1bc31ce64e80fb81e82f49e5a4426c57521fa697488f01a8132d03113608af"),
    (".config", "720e55ec23bd89d3597fb6a3927bbb5894f6853b2b5c448f2930b4771ffc41c4"),
    ("arch/arm64/boot/Image", "f75a63c99407a0045a8f6446e1baac562c5a659f9af7fcf412227e4b98373635"),
    ("System.map", "024974852f859ee19445c617c93ec77ab2e278e6a9d2f2a139cf3051738f28de"),
    ("/input/stock.cpio.xz", "61147c75e87511d0e8e401798ef8fd4f3acf10c513833442411fcb3d5e8ffaba"),
    (root / "ranges29.h", "52a5a7f5f3c6e946124c8d17b34a60e8d3111c5dd02e2e9c73edcae3d7d72891"),
    (root / "tree29.h", "67519223c09500143d98af21be4db60e026cd2a4caf0632362ba2d303b749a7e"),
    (root / "efi29.h", "c985d0cd1681d359ed9b451c5fdf937c07541091c06a261a3b45b17509c443bf"),
    (root / "view.h", "1b690ba7ccd6a7b88977f225d10fc6f38b1ac5a4b9eada5f59c7ee7f07b8dad8"),
]:
    if sha256(Path(file).read_bytes()).hexdigest() != digest:
        raise ValueError(file)


def edit(name, before, after, count=1):
    path = Path(name)
    text = path.read_text()
    if text.count(before) != count:
        raise ValueError((name, before))
    path.write_text(text.replace(before, after))


for src in [arm, main]:
    edit(src, "muyu_layout[248]", "muyu_layout[256]")
edit("init/Makefile", "KBUILD_BUILD_VERSION := M28", "KBUILD_BUILD_VERSION := M29")
edit(main, 'pr_info("M28 ', 'pr_info("M29 ', 10)
ranges = (root / "ranges29.h").read_text()
edit(fdt, "u64 muyu_final[6];", "u64 muyu_final[6];\n" + ranges + (root / "efi29.h").read_text())
edit(fdt, "\tmuyu_final[5] = 0x45464921;", "\tmuyu_final[5] = 0x45464921;\n\tmw_efi(map);")
anchor = "static void muyu_modes(u64 *a)"
edit(arm, anchor, ranges + (root / "tree29.h").read_text() + "\nextern u64 muyu_stats[4];\n" + anchor)
edit(arm, 'p = fdt_getprop(tree, node, "bootargs", &n);',
     'mw_tree(tree, node, a);\n\tp = fdt_getprop(tree, node, "bootargs", &n);')
edit(arm, "a[22] = (unsigned long)_text;", """for (u32 i = 0; i < 4; ++i)
				a[248+i] = muyu_stats[i];
			a[22] = (unsigned long)_text;""")
anchor = "static void __init muyu_parse_report(void)"
edit(main, anchor, (root / "view.h").read_text() + "\n" + anchor)
edit(main, "u32 sources = (u32)a[25], shape = 0;", """u32 sources = (u32)a[25], shape = 0;
	struct mv_report r = { .status = 0xff };
	u64 regions[8];

	memcpy(regions, &a[248], sizeof(regions));""")
edit(main, "pair = muyu_summary((const char *)tmp, MC_CFG);", """pair = muyu_summary((const char *)tmp, MC_CFG);
		memzero_explicit(tmp, 888);
		r.status = mv_compare(src, MC_TOTAL, tmp, MC_TOTAL, &r);""")
edit(main, "224 * sizeof(u64)", "232 * sizeof(u64)")
edit(main, 'pr_info("M29 XBC=', r'''pr_info("M29 ranges desc=%llx wb=%llu conventional=%llu types=%016llx\n",
		regions[0], regions[1], regions[2], regions[3]);
	pr_info("M29 banks masks=%llx counts=%016llx declared=%llx requested=%llx\n",
		regions[4], regions[5], regions[6], regions[7]);
	pr_info("M29 view=%02x zeros=%u rows=%u parents=%04x children=%x pair=%05x/%05x\n",
		r.status, r.tail, r.rows, r.parents, r.children, r.original, r.candidate);
	pr_info("M29 XBC=''')
