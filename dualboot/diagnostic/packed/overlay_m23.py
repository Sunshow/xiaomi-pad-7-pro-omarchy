# SPDX-License-Identifier: GPL-2.0-only
"""Read-only #M23 measurements in an isolated copy of #M22."""
from hashlib import sha256
from pathlib import Path

arm = "drivers/firmware/efi/libstub/arm64.c"
main = "init/main.c"
if not (Path("/.dockerenv").exists() and Path.cwd().name == "k23" and
        Path("/tmp") in Path.cwd().parents and Path("/input") in Path(__file__).resolve().parents):
    raise SystemExit("disposable builder required")
for name, want in [
    ("arch/arm64/boot/Image", "d8fe570e0f4d76489b9aa6b6512824c9c6e298762ab60294ee0bc79fdaba34f2"),
    (".config", "720e55ec23bd89d3597fb6a3927bbb5894f6853b2b5c448f2930b4771ffc41c4"),
    ("System.map", "5048b88657c4759a852c0478348bf471b4fecab7326717689ae62acd8392f2fa"),
    ("init/Makefile", "90d0374631493555ec0dd6243cbfb0b268fb38986e6c925d6c2e2e35cdf25958"),
    (main, "2303d93a74ba06ff04ba6d26f73cacebd3b99d483324890ad2dc80019c57340e"),
    (arm, "5a11904cc63f0518bdbf882cf0ffdfee94b22094f6fbcfe233bf1ebe1dc14f17"),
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


edit("init/Makefile", "KBUILD_BUILD_VERSION := M22", "KBUILD_BUILD_VERSION := M23")
edit(main, 'pr_info("M22 ', 'pr_info("M23 ', 6)
edit(main, "rd = (a[14] >> 16) & 0x7f;", "rd = (a[14] >> 16) & 0x7f;\n\tu32 info = a[14] >> 32;")
end = "(rd >> 6) & 1);"
edit(main, end, end + r'''
	pr_info("M23 gap=%u cfg=%u zero=%u page=%u\n",
		info & 32767, (info >> 15) & 32767, (info >> 30) & 1, info >> 31);''')
anchor = "static u64 muyu_compare(const u64 *a)"
edit(arm, anchor, Path(__file__).with_name("gap.h").read_text() + "\n" + anchor)
edit(arm, """if (result == 0x2103)
		result |= (u64)rd_check((const u8 *)a[3], (u32)a[4]) << 16;""",
     """if (result == 0x2103) {
		const u8 *p = (const u8 *)a[3];
		u32 size = (u32)a[4], parts = rd_check(p, size);

		result |= (u64)parts << 16;
		result |= (u64)rd_gap(p, size, parts) << 32;
	}""")
