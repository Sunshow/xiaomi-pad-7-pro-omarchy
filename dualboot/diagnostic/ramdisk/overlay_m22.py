# SPDX-License-Identifier: GPL-2.0-only
"""Read the original ramdisk only after both #M21 comparisons pass."""
from hashlib import sha256
from pathlib import Path

base = Path("/input")
arm, main = "drivers/firmware/efi/libstub/arm64.c", "init/main.c"
if (not Path("/.dockerenv").exists() or Path.cwd().name != "k22" or
        Path("/tmp") not in Path.cwd().parents or base not in Path(__file__).resolve().parents):
    raise SystemExit("isolated builder required")
for name, want in [
    ("arch/arm64/boot/Image", "d6ac000da970a1921ff381e85cf3b263151b387bec93ba9ff352d0f6b24bee9b"),
    (".config", "720e55ec23bd89d3597fb6a3927bbb5894f6853b2b5c448f2930b4771ffc41c4"),
    ("System.map", "96818ff2374f601e9b937563107629e59be4921b3b5a637439e181cb7ccdc7aa"),
    ("init/Makefile", "1ced8466c5e62a6226899470f306554a616ec739c3edeba155c5b00361391746"),
    (main, "0c3869a226fe8887c354c0c182370f05e6ffdfa76c1f65a77a2283ab7fbe92dc"),
    (arm, "0e8cc38d2d0b22f47eafe4a160928ab006e379d24de8fdab23dee72c40b4c33a"),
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


edit("init/Makefile", "KBUILD_BUILD_VERSION := M21", "KBUILD_BUILD_VERSION := M22")
edit(main, 'pr_info("M21 ', 'pr_info("M22 ', 5)
edit(main, "const u64 *a = muyu_layout;", """const u64 *a = muyu_layout;
	u32 check = a[14] & 0xffff, rd = (a[14] >> 16) & 0x7f;""")
edit(main, "a[14] == 0x21", "check == 0x21", 8)
edit(main, "check == 0x2102 || check == 0x2103));",
     r'''check == 0x2102 || check == 0x2103));
	pr_info("M22 parts trailer=%u vendor=%u stock=%u prefix=%u slotB=%u normal=%u exact=%u\n",
		rd & 1, (rd >> 1) & 1, (rd >> 2) & 1, (rd >> 3) & 1,
		(rd >> 4) & 1, (rd >> 5) & 1, (rd >> 6) & 1);''')
header = Path(__file__).with_name("parts.h").read_text()
marker = "static u64 muyu_compare(const u64 *a)"
edit(arm, marker, header + "\n" + marker)
edit(arm, "result |= 2;\n\treturn result;", """result |= 2;
	if (result == 0x2103)
		result |= (u64)rd_check((const u8 *)a[3], (u32)a[4]) << 16;
	return result;""")
