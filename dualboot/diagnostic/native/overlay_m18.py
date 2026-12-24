# SPDX-License-Identifier: GPL-2.0-only
"""Add boot shim reports to a disposable, verified #M17 Linux tree."""
import hashlib
from pathlib import Path

pins = {
    "arch/arm64/include/asm/m17-reference.inc": "b21391f7875333a61aaa8c0b70c4ad263d6f7b95432ce8dc673cc5344c0baa9d",
    "arch/arm64/include/asm/m17-window.h": "380274504a53ff81e5062461ad95f0f28e58876bec93dd51bf869a77f56c24bd",
    ".config": "50b946210116af86ba937e430a99f26c36a07ba39e92396f493be87d73f358f1",
    "/input/sm8635-xiaomi-muyu.dtb": "66357910795f5b142fe307973620b1255ec213249c2a5c42b32c845c1de6d466",
    "/input/stock.cpio.xz": "61147c75e87511d0e8e401798ef8fd4f3acf10c513833442411fcb3d5e8ffaba",
    "System.map": "2d2b7d2507b5cf4f53261530767d94d25108f6c62c87c9559dbff759f2783cf0",
    "arch/arm64/boot/Image": "7c91dbf5963bcb3555dcaa7f111824aa7404a3dcc9835e9b28e9f660d2d84bd9",
    "arch/arm64/kernel/entry-common.c": "3e174fdb7d317cd5bc4cdffeca920431f5a91641b05b7f783cdb461e2c7dbc51",
    "arch/arm64/kernel/head.S": "75f2fac1f14682a433ca3f220d2c6ca8b5f139a45f135c3f3b59a0cb7764f7de",
    "arch/arm64/kernel/image-vars.h": "e9679f81c8902bac95940351fa7bbe8b24da41d95a4a9c1199b801ac85c79540",
    "arch/arm64/kernel/smp.c": "84680517f3bc27ff0b20c8135efe1a624340f4bcb67b8029bafe06f79266dca2",
    "drivers/firmware/efi/earlycon.c": "b2f170777ef40da9dd1b94a8a844602334960cc6577f27e9a8be6426036c3d69",
    "drivers/firmware/efi/libstub/arm64-stub.c": "d1a596243d222c088858abe51ca5a3c2ac76fa11e827900bf2cdaa206e2e8d90",
    "drivers/firmware/efi/libstub/arm64.c": "77929e91023416973e06a9a8aad8ea0c4ec081fd601c927a61615bb2e6c5a6e0",
    "drivers/firmware/efi/libstub/fdt.c": "588908441645d942faf0fa4fa3cb587252f008c0af9e56ef96761e643feda595",
    "drivers/firmware/efi/libstub/kaslr.c": "a47933b0b329e403cf5525051fa4c235c7526f3ec4ebee4b09a6742532abe6ed",
    "drivers/irqchip/irq-gic-v3-its.c": "e4d9575b660ed3fe253013749708c7afbf7b0f4066328c9ad9522638824f8afa",
    "drivers/irqchip/irq-gic-v3.c": "14b87acd39bd3b36cf21e9501f4cd8bc7468f6e66b9e40718d0cf2dac8c145bb",
    "fs/kernfs/dir.c": "eaae0ae4c918cd89c23fd065334571b2c32ca48d6246e8df19dc87ea1554f68d",
    "init/Makefile": "0d4434dd1ac6ba9753e98677e6f8fc4c0510e330711736a9c82ad509e2bac69f",
    "init/main.c": "24326035b92128c40a25102a135cfd3129af1265dcddb05275925ee2f53f3683",
}

src = Path(__file__).resolve().parent
if not Path("/.dockerenv").exists() or not src.is_relative_to("/input"):
    raise SystemExit("isolated build copy required")
for name, digest in pins.items():
    if hashlib.sha256(Path(name).read_bytes()).hexdigest() != digest:
        raise SystemExit("unexpected #M17 input: " + name)

files = {name: Path(name).read_text().replace("M17", "M18")
         for name in pins if name.endswith((".c", ".h", ".S")) or name == "init/Makefile"}


def replace(file, old, new):
    if files[file].count(old) != 1:
        raise SystemExit("unexpected #M17 source: " + file + " / " + old)
    files[file] = files[file].replace(old, new)


# Keep the positions of all previous records, including the reference table.
header = "arch/arm64/include/asm/m17-window.h"
replace(header, "struct muyu_history {", """struct muyu_path {
	u64 image;
	u64 observed;
	u32 count;
	u32 first;
	u32 last;
	u32 mark;
};

struct muyu_history {""")
replace(header, "struct muyu_sample efi[3];", """struct muyu_sample efi[3];
	u8 gap[48];
	struct muyu_path path[2];""")
main = "init/main.c"
replace(main, 'static __init noinline void muyu_watch(unsigned int stage)',
        (src / 'm18-path.inc').read_text() + '\nstatic __init noinline void muyu_watch(unsigned int stage)')
replace(main, '\t\tpr_warn("M18 @S%08llX T%08llX\\n", muyu_record.efi[0].base, s.base);',
        '\t\tmuyu_path_report(s.base);')
for name, content in files.items():
    if Path(name).read_text() != content:
        Path(name).write_text(content)

# Regenerate the table after linking. Even a small layout change may
# affect the operands of PC-relative instructions in the measured area.
Path("arch/arm64/include/asm/m17-reference.inc").write_text(
    ".original = { 0 }, .stable = { 0 }, .skip = { 0 }\n")
