# SPDX-License-Identifier: GPL-2.0-only
"""Add the 64 KiB handoff probe to an isolated copy of the verified #M16 tree."""
import hashlib
from pathlib import Path

pins = {
    "arch/arm64/include/asm/m16-window.h": "ff3e6d2b5a5d92861e236bd2ab7cbc7c8ccf498cba516a9a6edb7af5ddf84e24",
    ".config": "50b946210116af86ba937e430a99f26c36a07ba39e92396f493be87d73f358f1",
    "/input/sm8635-xiaomi-muyu.dtb": "66357910795f5b142fe307973620b1255ec213249c2a5c42b32c845c1de6d466",
    "/input/stock.cpio.xz": "61147c75e87511d0e8e401798ef8fd4f3acf10c513833442411fcb3d5e8ffaba",
    "System.map": "570a65469f86b19c7d79e16292df0a41dca1f5c93dc1d1dcb3b25c1d0c0783e3",
    "arch/arm64/boot/Image": "ec825893336437524bb0057dc76a426eefb6bdd4bca266a0df71ab3e305d09e5",
    "arch/arm64/kernel/entry-common.c": "3e174fdb7d317cd5bc4cdffeca920431f5a91641b05b7f783cdb461e2c7dbc51",
    "arch/arm64/kernel/head.S": "b9c330c5c7057076597f3ac0fbe5d8a8498373bc06d3b3667bf2c1f7aedc7d51",
    "arch/arm64/kernel/image-vars.h": "515dd800963c5e951c070759fa25544417c4d0f11b197229bc3c59feff673710",
    "arch/arm64/kernel/smp.c": "dac6f948355a12dfcc67d8d860b0b09afbaa6219e0a9fdfcf59c5f66e1af4494",
    "drivers/firmware/efi/earlycon.c": "c54c5da433b54ef8926e6704e914dd642fd09924dd719a759607b6373826a494",
    "drivers/firmware/efi/libstub/arm64-stub.c": "18c1de8540d4d5d0e2dcb97c067ad6e00886e8e6e683a7c5d7d5790182072551",
    "drivers/firmware/efi/libstub/arm64.c": "1fdf7447fb60d72eb60c35b2f6996664918b88da7590b935f6156a49801aaa13",
    "drivers/firmware/efi/libstub/fdt.c": "588908441645d942faf0fa4fa3cb587252f008c0af9e56ef96761e643feda595",
    "drivers/firmware/efi/libstub/kaslr.c": "a47933b0b329e403cf5525051fa4c235c7526f3ec4ebee4b09a6742532abe6ed",
    "drivers/irqchip/irq-gic-v3-its.c": "f5719815bb72e88ade253b557a41f8e6790cf2a2d06a60163a203b2a25a62e36",
    "drivers/irqchip/irq-gic-v3.c": "60f1246f7873dede785711751fb94fd6aff1756ecafe288d8d4681522704289c",
    "fs/kernfs/dir.c": "77bc7c191726085acb087845517be4501c652ce4bc950ab4f5c70df57322aaf5",
    "init/Makefile": "4271f8be3ce31079cd91047af58e9ec47e4dc2a97d170697e96ef167d0a52dec",
    "init/main.c": "442cb2286063e4a2a32322fa6231904085979c2e4000a6f820850f2643be2c4e",
}

src = Path(__file__).resolve().parent
if not Path("/.dockerenv").exists() or not src.is_relative_to("/input"):
    raise SystemExit("isolated build copy required")
for name, digest in pins.items():
    if hashlib.sha256(Path(name).read_bytes()).hexdigest() != digest:
        raise SystemExit("unexpected #M16 input: " + name)

files = {name: Path(name).read_text().replace("M16", "M17")
         for name in pins if name.endswith((".c", ".h", ".S")) or name == "init/Makefile"}


def replace(file, old, new):
    if files[file].count(old) != 1:
        raise SystemExit("unexpected #M16 source: " + file + " / " + old)
    files[file] = files[file].replace(old, new)


header = Path("arch/arm64/include/asm/m17-window.h")
reference = header.with_name("m17-reference.inc")
if header.exists() or reference.exists():
    raise SystemExit("unexpected local header or reference")
replace("arch/arm64/kernel/image-vars.h", "PROVIDE(__efistub_muyu_record",
        "PROVIDE(__efistub_muyu_table = muyu_table);\nPROVIDE(__efistub_muyu_record")
for file in ("arch/arm64/kernel/head.S", "drivers/firmware/efi/libstub/arm64-stub.c",
             "drivers/firmware/efi/libstub/arm64.c"):
    replace(file, "<asm/m16-window.h>", "<asm/m17-window.h>")
for file, section in [("arch/arm64/kernel/head.S", "entry"), ("init/main.c", "kernel")]:
    # The inserted #M16 text was versioned above together with the other sources.
    old = (src / f"m16-{section}.inc").read_text().replace("M16", "M17")
    replace(file, old, (src / f"m17-{section}.inc").read_text())
main = "init/main.c"
for phase in (8, 7, 6):
    replace(main, f"muyu_watch({phase});", f"muyu_watch({phase+1});")
replace(main, '\tafter_dashes = parse_args("Booting kernel",',
        '\tmuyu_watch(6);\n\tafter_dashes = parse_args("Booting kernel",')
panel = "drivers/firmware/efi/earlycon.c"
replace(panel, "static void muyu_stage(", (src / "m17-panel.inc").read_text() +
        "\nstatic void muyu_stage(")
replace(panel, '\t\tif (memcmp(s + k, "M17 ", 4) || s[k+4]',
        '''		if (memcmp(s + k, "M17 ", 4))
			continue;
		if (s[k+4] == '@' || s[k+4] == '!') {
			muyu_detail(s + k + 4, n - k - 4);
			return;
		}
		if (s[k+4]''')

header.write_text((src / header.name).read_text())
# First link only. span_m17.py fills these fixed-size arrays. Never package
# until a second link reproduces the input region and reference exactly.
reference.write_text(".original = { 0 }, .stable = { 0 }, .skip = { 0 }\n")
for name, content in files.items():
    if Path(name).read_text() != content:
        Path(name).write_text(content)
