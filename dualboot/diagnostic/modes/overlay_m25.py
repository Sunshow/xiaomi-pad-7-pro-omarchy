# SPDX-License-Identifier: GPL-2.0-only
"""Observe mode keys in an isolated #M24 copy."""
from hashlib import sha256
from pathlib import Path

arm = "drivers/firmware/efi/libstub/arm64.c"
main = "init/main.c"
if not (Path("/.dockerenv").exists() and Path.cwd().name == "k25" and
        Path("/tmp") in Path.cwd().parents and Path("/input") in Path(__file__).resolve().parents):
    raise SystemExit("disposable builder required")
for name, want in [
    ("arch/arm64/boot/Image", "6a5b03476894a66ad80c7a961fa8e04861c4bd9fb212deab35664b8cb384e843"),
    (".config", "720e55ec23bd89d3597fb6a3927bbb5894f6853b2b5c448f2930b4771ffc41c4"),
    ("System.map", "3e4778aebf75e9d442a38a1c9ba47f83cd56cd7e8470441de424bd3f9e0a8195"),
    ("init/Makefile", "1630484af0f7a1a4bce06909f4d5425ba1aacb23aca03e2d6e159752c191e456"),
    (main, "1ae71c58fd6b690b17b9e53c02d96944f5edc1ad872971503100c2bf34522a08"),
    (arm, "5891982b01c535bf1bba798eaac9c711d7ea6e63c4b5b7d2a143ff2b30daddb6"),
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


edit("init/Makefile", "KBUILD_BUILD_VERSION := M24", "KBUILD_BUILD_VERSION := M25")
edit(main, 'pr_info("M24 ', 'pr_info("M25 ', 8)
edit(main, "a[8], a[9],", "a[8] & 0xffffffffULL, a[9],")
edit(main, 'pr_info("M25 preload=%03x\\n", (u32)(a[7] >> 32));',
     'pr_info("M25 args=%u cmd=%04x cfg=%04x\\n", (u32)(a[7] >> 32),\n'
     '\t\t(u32)((a[8] >> 32) & 0xffff), (u32)(a[8] >> 48));')
edit(arm, "#include <linux/efi.h>", "#include <linux/efi.h>\n#include <linux/libfdt.h>")
anchor = "static u64 muyu_compare(const u64 *a)"
extra = "\n".join(Path(__file__).with_name(name).read_text() for name in ("flags.h", "read.h"))
edit(arm, anchor, extra + "\n" + anchor)
edit(arm, "a[14] = muyu_compare(a);",
     "a[14] = muyu_compare(a);\n\t\t\tif ((a[14] & 0xffff) == 0x2103)\n\t\t\t\tmuyu_modes(a);")
