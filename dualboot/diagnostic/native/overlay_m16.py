# SPDX-License-Identifier: GPL-2.0-only
"""Add two early observation windows to an isolated copy of the verified #M15 tree."""
import hashlib
from pathlib import Path

pins = {
    ".config": "50b946210116af86ba937e430a99f26c36a07ba39e92396f493be87d73f358f1",
    "/input/sm8635-xiaomi-muyu.dtb": "66357910795f5b142fe307973620b1255ec213249c2a5c42b32c845c1de6d466",
    "/input/stock.cpio.xz": "61147c75e87511d0e8e401798ef8fd4f3acf10c513833442411fcb3d5e8ffaba",
    "System.map": "672c7ec49e81ce9461fc374f1631bcf0780beed880eed1af3000640e5f7c1ec9",
    "arch/arm64/boot/Image": "e8efa66f95fa5915ed8afa80e98451b47fe79e919c2798510b70bf2ebb2603b8",
    "arch/arm64/kernel/entry-common.c": "3e174fdb7d317cd5bc4cdffeca920431f5a91641b05b7f783cdb461e2c7dbc51",
    "arch/arm64/kernel/head.S": "6a8dfa18d17008b6f2c03dceb072bcb9daebd1a2df6f096baf975888167e5e1b",
    "arch/arm64/kernel/image-vars.h": "8abdbadb7c4c778256861cfd38ff8591673bf3b64ef09130424096b1380ef11d",
    "arch/arm64/kernel/smp.c": "90576694ed82c6bdd99c155fa8784ea0b9a2c1409e062954121d1459b33316d8",
    "drivers/firmware/efi/earlycon.c": "df40d5026dca80be75e96879f354119fe146690ad2774fe8ec31bdd988c6e1f3",
    "drivers/firmware/efi/libstub/arm64-stub.c": "3d2498751064b1f6878d8099641c0c0acfeec3e6bdbeb6130f54197f56ae3012",
    "drivers/firmware/efi/libstub/arm64.c": "41fa53bf2493a5b7b3fc52717d46f402daa4c505a08a60af572f350875edeca8",
    "drivers/firmware/efi/libstub/fdt.c": "588908441645d942faf0fa4fa3cb587252f008c0af9e56ef96761e643feda595",
    "drivers/firmware/efi/libstub/kaslr.c": "a47933b0b329e403cf5525051fa4c235c7526f3ec4ebee4b09a6742532abe6ed",
    "drivers/irqchip/irq-gic-v3-its.c": "fe52967e0ca077108091a3047794bd9b054163216636dfe3498497091df9574a",
    "drivers/irqchip/irq-gic-v3.c": "d69ed80837fba5f9a2066204874ec18b60c329eb01a389b825396a8be8663e13",
    "fs/kernfs/dir.c": "7ae6bd050fbc08077b6811df0480a705f8c2f6f2dc38c33a14905eeade463746",
    "init/Makefile": "eb849f5242a70ce78347f5d464e053339349312fbbf3ccca1e9cccc2204139f9",
    "init/main.c": "2808580409e1af0feedbce45cb2f7c176f0098c76eb5bc01895ce64a183a6ed8",
}

src = Path(__file__).resolve().parent
if not Path("/.dockerenv").exists() or not src.is_relative_to("/input"):
    raise SystemExit("isolated build copy required")
for name, digest in pins.items():
    if hashlib.sha256(Path(name).read_bytes()).hexdigest() != digest:
        raise SystemExit("unexpected #M15 input: " + name)

files = {name: Path(name).read_text().replace("M15", "M16")
         for name in pins if name.endswith((".c", ".h", ".S")) or name == "init/Makefile"}


def replace(file, old, new):
    if files[file].count(old) != 1:
        raise SystemExit("unexpected #M15 source: " + file + " / " + old)
    files[file] = files[file].replace(old, new)


header = Path("arch/arm64/include/asm/m16-window.h")
if header.exists():
    raise SystemExit("unexpected local header")
replace("arch/arm64/kernel/image-vars.h", "PROVIDE(__efistub__text",
        "PROVIDE(__efistub_muyu_record = muyu_record);\nPROVIDE(__efistub__text")
replace("arch/arm64/kernel/head.S", "\tbl\tpreserve_boot_args\n",
        "\tbl\tpreserve_boot_args\n#include <asm/m16-window.h>\n" +
        (src / "m16-entry.inc").read_text())

# Hold the first two samples in the EFI stub's original writable data.
# After ExitBootServices copy the records to the target's own .init.data.
stub = "drivers/firmware/efi/libstub/arm64-stub.c"
replace(stub, '#include "efistub.h"', '''#include "efistub.h"
#include <asm/m16-window.h>

struct muyu_sample muyu_pending[2];''')
replace(stub, "\tunsigned long kernel_size,", "\tefi_status_t ret;\n\tunsigned long kernel_size,")
replace(stub, "\treturn efi_kaslr_relocate_kernel(",
        """	muyu_read(&muyu_pending[0], *image_addr, *image_addr);
	ret = efi_kaslr_relocate_kernel(""")
replace(stub, "\t\t\t\t\t efi_kaslr_get_phys_seed(image_handle));",
        """					 efi_kaslr_get_phys_seed(image_handle));
	if (ret == EFI_SUCCESS)
		muyu_read(&muyu_pending[1], *image_addr, *image_addr);
	return ret;""")

arm = "drivers/firmware/efi/libstub/arm64.c"
replace(arm, "void __noreturn efi_enter_kernel(", """#include <asm/m16-window.h>

extern struct muyu_sample muyu_pending[2];

void __noreturn efi_enter_kernel(""")
replace(arm, "\tmuyu_enter_native(entrypoint,", """	unsigned long off = (unsigned long)&muyu_record - (unsigned long)_text;
	struct muyu_history *record;

	if (off >= (unsigned long)__inittext_end - (unsigned long)_text &&
	    off <= (unsigned long)_edata - (unsigned long)_text - sizeof(*record) &&
	    entrypoint <= ULONG_MAX - off - sizeof(*record)) {
		record = (struct muyu_history *)(entrypoint + off);
		if (READ_ONCE(record->magic) == MUYU_VALID) {
			record->efi[0] = muyu_pending[0];
			record->efi[1] = muyu_pending[1];
			muyu_read(&record->efi[2], entrypoint, entrypoint);
		}
	}
	muyu_enter_native(entrypoint,""")

main = "init/main.c"
replace(main, "asmlinkage __visible __init __no_sanitize_address __noreturn __no_stack_protector",
        (src / "m16-kernel.inc").read_text() +
        "\nasmlinkage __visible __init __no_sanitize_address __noreturn __no_stack_protector")
for phase, line in [(4, "set_task_stack_end_magic(&init_task);"),
                    (5, "muyu_sample_kernfs(0);"), (6, "sched_init();"),
                    (7, "muyu_sample_kernfs(2);"), (8, "muyu_sample_kernfs(3);")]:
    hook = "muyu_now(&muyu_first);" if phase == 4 else f"muyu_watch({phase});"
    replace(main, "\t" + line, "\t" + hook + "\n\t" + line)

header.write_text((src / header.name).read_text())
for name, content in files.items():
    if Path(name).read_text() != content:
        Path(name).write_text(content)
