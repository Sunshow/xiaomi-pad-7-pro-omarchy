# SPDX-License-Identifier: GPL-2.0-only
"""Only report the EFI exercise and compare request geometry in a Linux test."""
from hashlib import sha256
from pathlib import Path

root = Path(__file__).resolve().parent
if not (Path("/.dockerenv").is_file() and Path.cwd().name == "k31" and
        Path("/tmp") in Path.cwd().parents and root == Path.cwd().parent/"src"):
    raise SystemExit("isolated kernel tree required")
main = Path("init/main.c")
arm = Path("drivers/firmware/efi/libstub/arm64.c")
mk = Path("init/Makefile")
for file, digest in [
    ("arch/arm64/boot/Image", "326e59999e71f51a821ed297f50a9d6e6589a0ca40e82ae0c1c9d7c26874eb8b"),
    ("System.map", "86177ac086ddd264a6a02f0cb772edc5350f8264789cf38a897074886698e4f4"),
    (main, "dd4d2cce40dc15a4c96c8b7ef6da119da43cdd1389e0803be2fa54aa3ef710ed"),
    (mk, "21d3b6f79b9087c4b5ffd7ec17528b0a29c01ee83b0090434c7be4f805cb1ebf"),
    (arm, "623f7a181f5b7ae8466d3f3dc6127eeff5aa09451ab059eb4ca59c20467e26bb"),
    ("drivers/firmware/efi/libstub/fdt.c", "cb246b7bdb518bb6c670b0879b6df52af9894db2867a8047c00f7c110ff76eda"),
    (".config", "720e55ec23bd89d3597fb6a3927bbb5894f6853b2b5c448f2930b4771ffc41c4"),
    ("/input/stock.cpio.xz", "61147c75e87511d0e8e401798ef8fd4f3acf10c513833442411fcb3d5e8ffaba"),
    (root/"geometry31.h", "b756787364fb4ff11156967ff0dd8d77ef37f8365a1dcb9c10e42a5ef7df36fd"),
]:
    if sha256(Path(file).read_bytes()).hexdigest() != digest:
        raise ValueError(file)


def swap(s, old, new, n=1):
    if s.count(old) != n:
        raise ValueError(old)
    return s.replace(old, new)


a = swap(arm.read_text(), "static void mw_tree(", (root/"geometry31.h").read_text() + "\nstatic void mw_tree(")
line = "md_request(tree, node, mw_read64(p), a + 137);"
a = swap(a, line, line+"\n                m31_match(tree, node, mw_read64(p), a + 144);")
m = swap(main.read_text(), 'pr_info("M30 ', 'pr_info("M31 ', 16)
m = swap(m, "u64 regions[8], req[6];", "u64 regions[8], req[6], probe = a[143], geometry = a[144];")
m = swap(m, 'pr_info("M31 sources', r'''pr_info("M31 probe=%016llx geometry=%04llx\n", probe, geometry);
    pr_info("M31 sources''')
ver = swap(mk.read_text(), "KBUILD_BUILD_VERSION := M30", "KBUILD_BUILD_VERSION := M31")
mk.write_text(ver)
main.write_text(m)
arm.write_text(a)
