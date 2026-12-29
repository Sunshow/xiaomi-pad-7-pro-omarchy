# SPDX-License-Identifier: GPL-2.0-only
"""Consume the EFI rehearsal summary before the existing scratch space is erased."""
from hashlib import sha256
from pathlib import Path

base = Path(__file__).resolve().parent
if not (Path("/.dockerenv").is_file() and Path.cwd().name == "k32" and
        Path("/tmp") in Path.cwd().parents and base == Path.cwd().parent/"src"):
    raise SystemExit("isolated k32 tree required")
main = Path("init/main.c")
mk = Path("init/Makefile")
for path, digest in [
    ("arch/arm64/boot/Image", "4d355fb3ce91639c7bbe6c86fc69fcc42729d8e4a5afb053d004e985341b7785"),
    ("System.map", "e8c5e1c2064ada36d02fc976940d8d835e5a87c2079f1765a14cd7078c395f69"),
    (main, "7c89bbb8e3f78d34b3bf63fb3e317db2c05ff9190dce5671402dc7e3ccc93436"),
    (mk, "df28270598a96475004b1ab0c02060f75be549390bf6951007809a1ba3efa85d"),
    ("drivers/firmware/efi/libstub/arm64.c", "063268779594cfb6d3aebd3a2ad54fcb6b7d0daecdab77faa9307cf5e5108c8c"),
    ("drivers/firmware/efi/libstub/fdt.c", "cb246b7bdb518bb6c670b0879b6df52af9894db2867a8047c00f7c110ff76eda"),
    (".config", "720e55ec23bd89d3597fb6a3927bbb5894f6853b2b5c448f2930b4771ffc41c4"),
    ("/input/stock.cpio.xz", "61147c75e87511d0e8e401798ef8fd4f3acf10c513833442411fcb3d5e8ffaba"),
]:
    if sha256(Path(path).read_bytes()).hexdigest() != digest:
        raise ValueError(path)
s = main.read_text()
tag = 'pr_info("M31 '
if s.count(tag) != 17 or s.count("geometry = a[144];") != 1 or s.count(tag+"probe=") != 1:
    raise ValueError("report layout")
s = s.replace("geometry = a[144];", "geometry = a[144];\n\tu64 guard = a[145], tree = a[146], hw = a[147], pair32 = a[148];")
s = s.replace(tag+"probe=", r'''pr_info("M32 guard=%016llx treecopy=%016llx board=%016llx paircopy=%016llx\n",
            guard, tree, hw, pair32);
    pr_info("M31 probe=''').replace(tag, 'pr_info("M32 ')
v = mk.read_text()
if v.count("KBUILD_BUILD_VERSION := M31") != 1:
    raise ValueError("version")
main.write_text(s)
mk.write_text(v.replace("KBUILD_BUILD_VERSION := M31", "KBUILD_BUILD_VERSION := M32"))
