"""Instrument a disposable #11 build with Linux boot console milestones."""
# SPDX-License-Identifier: MIT
from pathlib import Path
import hashlib

pins = {
    "init/main.c": "e59c5c7479705c6f30b69a80d3573d96b5ee8130fa62d4327fe65e90705ad5a1",
    "init/Makefile": "411333a4cd6ffb4f4a18f25ea0988b5e5f2dc59b51397d2e423c434d6df9f9f1",
    "drivers/firmware/efi/earlycon.c": "fcaef38febd01bc6680426ef23656e84fa4b6e26b8a9d05f3ef2d36964fdbb7f",
    ".config": "720e55ec23bd89d3597fb6a3927bbb5894f6853b2b5c448f2930b4771ffc41c4",
    "arch/arm64/boot/Image": "6dfe762033e2ccacd2885ceb7b2604d420bf991814d63a0d829826e58cc26935",
    "/input/stock.cpio.xz": "61147c75e87511d0e8e401798ef8fd4f3acf10c513833442411fcb3d5e8ffaba",
}
if Path(__file__).resolve().parent != Path("/input") or not Path("/.dockerenv").exists():
    raise SystemExit("isolated copy required")
for name, digest in pins.items():
    if hashlib.sha256(Path(name).read_bytes()).hexdigest() != digest:
        raise SystemExit(f"unexpected input: {name}")


def one(source, before, after):
    if source.count(before) != 1:
        raise SystemExit(f"unexpected occurrence count: {before}")
    return source.replace(before, after)


cfg = one(Path(".config").read_text(), " loglevel=7 ignore_loglevel ",
          " earlycon=efifb keep_bootcon loglevel=5 ")
cfg = one(cfg, "# CONFIG_FONTS is not set", "CONFIG_FONTS=y\nCONFIG_FONT_TER16x32=y")
src = Path("init/main.c").read_text()
for call, label in [
    ("setup_arch(&command_line)", "A0 setup_arch"),
    ("early_irq_init()", "A1 before init_IRQ"),
    ("init_IRQ()", "A2 init_IRQ"),
    ("time_init()", "A3 time_init"),
    ("call_function_init()", "A4 before local irq enable"),
    ("local_irq_enable()", "A5 local irq on"),
    ("console_init()", "A6 console_init"),
    ("arch_cpu_finalize_init()", "A7 CPU finalized"),
    ("kcsan_init()", "A8 before rest_init"),
    ("smp_prepare_cpus(setup_max_cpus)", "B0 SMP prepared"),
    ("do_pre_smp_initcalls()", "B1 early initcalls"),
    ("smp_init()", "B2 SMP online"),
    ("page_alloc_init_late()", "B3 before driver setup"),
    ("do_basic_setup()", "C8 drivers"),
    ("wait_for_initramfs()", "C9 initramfs"),
]:
    line = "\n\t" + call + ";\n"
    src = one(src, line, line + '\tpr_warn("M10 ' + label + '\\n");\n')
src = one(src, "\t\tdo_initcall_level(level, command_line);",
          '\t\tpr_warn("M10 C%d %s\\n", level, initcall_level_names[level]);\n'
          '\t\tdo_initcall_level(level, command_line);')
driver = Path("drivers/firmware/efi/earlycon.c")
efi = one(driver.read_text(), "static const struct console *earlycon_console",
          "static struct console *earlycon_console")
# Drop the retained bootconsole before the device initcalls (including
# simplefb). Leave the original late initcall to unmap a successful mapping.
efi = one(efi, "\treturn efi_fb ? 0 : -ENOMEM;", r'''	if (!efi_fb) {
		pr_warn("M10 early framebuffer remap failed, closing efifb\n");
		unregister_console(earlycon_console);
		return -ENOMEM;
	}
	return 0;''')
efi = one(efi, "early_initcall(efi_earlycon_remap_fb);",
          r'''early_initcall(efi_earlycon_remap_fb);

static int __init muyu_finish_early_console(void)
{
	if (earlycon_console && console_is_registered(earlycon_console)) {
		pr_warn("M10 C5 end early console before device drivers\n");
		unregister_console(earlycon_console);
	}
	return 0;
}
fs_initcall_sync(muyu_finish_early_console);''')
Path(".config").write_text(cfg)
Path("init/main.c").write_text(src)
driver.write_text(efi)
with Path("init/Makefile").open("a") as out:
    out.write("\ninclude/generated/utsversion.h: KBUILD_BUILD_VERSION := M10\n"
              "include/generated/utsversion.h: KBUILD_BUILD_TIMESTAMP := Tue Dec 22 06:52:38 UTC 2026\n")
