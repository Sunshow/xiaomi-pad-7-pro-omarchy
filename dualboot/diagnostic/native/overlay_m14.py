# SPDX-License-Identifier: GPL-2.0-only
"""In a #M13 build copy, check the first four words of the faulting function."""
from pathlib import Path
import hashlib

pins = {
    "init/main.c": "b1c9e604d4403c025d29019a03f66727615ccb6acf51966720579492e9d6ccf7",
    "init/Makefile": "f7dcae5081d08a273e2875a2d6924eb17626c070602be8817d27430fa009b0a1",
    "fs/kernfs/dir.c": "b2b7957315ded72322890702dd91a386a02e7eddab4836545c1b1caa9ac6b24f",
    "drivers/firmware/efi/earlycon.c": "e02a09e86382a7ea17a96c57543349b75e865ef2a9d4c8235f4b4d8fada23c89",
    "drivers/irqchip/irq-gic-v3.c": "793d42f6d4680717386f7c549ab57d4a2aa9007c3eedb26e38468ff6eee98dc0",
    "drivers/irqchip/irq-gic-v3-its.c": "ad151d40d0d8c257144c12bc4cc1d0a5f3bf163ca77907e27a19d65496d5ad49",
    "arch/arm64/kernel/smp.c": "5a3eaa78b6f0635260d568a57a541302e87767debb2d3b88248c0c1de7df06f7",
    "arch/arm64/kernel/entry-common.c": "b4c469c7ff946122e4b5565138a13d97a5a7a34a1b7964d844ce58c78ad0b22f",
    "arch/arm64/boot/Image": "4debe25a356f74caf8ae0f0580f2c331286c6cd1dd84c617299f749c5b8ba704",
    "/input/stock.cpio.xz": "61147c75e87511d0e8e401798ef8fd4f3acf10c513833442411fcb3d5e8ffaba",
}
if Path(__file__).resolve().parent != Path("/input") or not Path("/.dockerenv").exists():
    raise SystemExit("isolated copy required")
for name, digest in pins.items():
    if hashlib.sha256(Path(name).read_bytes()).hexdigest() != digest:
        raise SystemExit(f"unexpected input: {name}")

for name in pins:
    if name.endswith(".c") or name == "init/Makefile":
        p = Path(name)
        text = p.read_text()
        if "M13" in text:
            p.write_text(text.replace("M13", "M14"))

# A data-side sample only. Do not touch the exception handler, instruction
# cache, CPU features or the body of the function under observation.
with Path("fs/kernfs/dir.c").open("a") as out:
    out.write(r"""
void __init muyu_sample_kernfs(unsigned int phase);
void __init muyu_sample_kernfs(unsigned int phase)
{
	const u32 *p = (const u32 *)kernfs_next_descendant_post;
	unsigned int mismatch;

	mismatch = (READ_ONCE(p[0]) != 0xd503233f);
	mismatch |= (READ_ONCE(p[1]) != 0xa9be7bfd) << 1;
	mismatch |= (READ_ONCE(p[2]) != 0x910003fd) << 2;
	mismatch |= (READ_ONCE(p[3]) != 0xa90153f3) << 3;
	pr_warn("M14 %c%u kernfs mismatch=%x\n", mismatch ? 'X' : 'T',
		phase, mismatch);
}
""")

p = Path("init/main.c")
src = p.read_text()
for line, addition in [
    ("#include <asm/sections.h>", "extern void __init muyu_sample_kernfs(unsigned int phase);"),
    ('\tpr_warn("M14 A0 setup_arch\\n");', "\tmuyu_sample_kernfs(0);"),
    ('\tpr_warn("M14 A7 CPU finalized\\n");', "\tmuyu_sample_kernfs(1);"),
    ("\tnet_ns_init();", "\tmuyu_sample_kernfs(2);"),
    ("\tvfs_caches_init();", "\tmuyu_sample_kernfs(3);"),
]:
    if src.count(line) != 1:
        raise SystemExit(line)
    src = src.replace(line, line + "\n" + addition)
p.write_text(src)
