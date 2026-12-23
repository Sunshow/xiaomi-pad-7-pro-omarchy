# SPDX-License-Identifier: GPL-2.0-only
"""In the #M14 build copy, record data reads and the faulting PC at boot."""
import hashlib
from pathlib import Path

pins = {
    "init/main.c": "3177dff98275ffbc773f6d05197cb09326ff9cd0cb917c26ab8f0220a65c45c4",
    "init/Makefile": "cd58aebdd5d264b18d31f8191fa6cfd17bc87973311e2c599fc9ad7b8d286c32",
    "arch/arm64/kernel/entry-common.c": "b4c469c7ff946122e4b5565138a13d97a5a7a34a1b7964d844ce58c78ad0b22f",
    "drivers/firmware/efi/earlycon.c": "dec9cb03b0472ba657cd859fa0fa5b9087c304af61b44c43e45a022cc8caa561",
    "arch/arm64/kernel/smp.c": "0f84377aa077dd30d2a9ee4bdea54187e208b10d868c19ec02675614b79681c9",
    "fs/kernfs/dir.c": "0fab2cc54ccece6ec67d73a63a4e876588cc76d0328ce8d6f65ffb269a999b45",
    "drivers/irqchip/irq-gic-v3.c": "aed46661896ffea04cdc2eb825a3f7040fdfa62ab7678ebefc6212c46063c4e5",
    "drivers/irqchip/irq-gic-v3-its.c": "fb3a3c21d06bfb83bba06453a8e9471547d690de825cfb3f7c351c49dd3dc83d",
    ".config": "50b946210116af86ba937e430a99f26c36a07ba39e92396f493be87d73f358f1",
    "arch/arm64/boot/Image": "a951f4f3229d543dae54c26b7d667d626275e3f88ed9eba2475884c2f5c617e2",
    "/input/stock.cpio.xz": "61147c75e87511d0e8e401798ef8fd4f3acf10c513833442411fcb3d5e8ffaba",
}
if Path(__file__).resolve().parent != Path("/input") or not Path("/.dockerenv").exists():
    raise SystemExit("isolated copy required")
for name, digest in pins.items():
    if hashlib.sha256(Path(name).read_bytes()).hexdigest() != digest:
        raise SystemExit(f"unexpected input: {name}")

def one(src, before, after):
    if src.count(before) != 1:
        raise SystemExit(f"expected one occurrence: {before}")
    return src.replace(before, after)

files = {name: Path(name).read_text().replace("M14", "M15")
         for name in pins if name.endswith(".c") or name == "init/Makefile"}

# Read each word exactly once. Halt the diagnostic if any known word differs
# before calling into that code. Keep a visible X marker during panic.
fs = "fs/kernfs/dir.c"
files[fs] = files[fs].split("void __init muyu_sample_kernfs(unsigned int phase);")[0] + r"""
#include <asm/sections.h>
#include <asm/memory.h>
void __init muyu_sample_kernfs(unsigned int phase);
void __init muyu_sample_kernfs(unsigned int phase)
{
	const u32 *p = (const u32 *)kernfs_next_descendant_post;
	u32 a = READ_ONCE(p[0]), b = READ_ONCE(p[1]);
	u32 c = READ_ONCE(p[2]), d = READ_ONCE(p[3]);
	unsigned int mask = (a != 0xd503233f) | ((b != 0xa9be7bfd) << 1) |
			    ((c != 0x910003fd) << 2) | ((d != 0xa90153f3) << 3);

	pr_warn("M15 %c%u kernfs mismatch=%x base=%llx words=%08x %08x %08x %08x\n",
		mask ? 'X' : 'T', phase, mask, (u64)__pa_symbol(_text), a, b, c, d);
	if (mask)
		panic("kernfs sample differs from the build");
}
"""
# Only report instructions in the core kernel text on a fatal early fault.
# Use the standard arm64 no-fault reader and retain the normal panic path.
arch = "arch/arm64/kernel/entry-common.c"
files[arch] = one(files[arch], "#include <asm/stacktrace.h>",
                  "#include <asm/stacktrace.h>\n#include <asm/sections.h>\n#include <asm/traps.h>")
files[arch] = one(files[arch], '\t__show_regs(regs);\n\tpanic("Unhandled exception");', r'''	if (system_state == SYSTEM_BOOTING && !user_mode(regs) &&
	    IS_ALIGNED(regs->pc, 4) && regs->pc >= (unsigned long)_text + 16 &&
	    regs->pc < (unsigned long)_etext)
		dump_kernel_instr(regs->pc);
	__show_regs(regs);
	panic("Unhandled exception");''')

for name, src in files.items():
    Path(name).write_text(src)
