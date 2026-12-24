# SPDX-License-Identifier: GPL-2.0-only
"""Report the preload result in an isolated copy of #M23."""
from hashlib import sha256
from pathlib import Path

arm = "drivers/firmware/efi/libstub/arm64.c"
main = "init/main.c"
if not (Path("/.dockerenv").exists() and Path.cwd().name == "k24" and
        Path("/tmp") in Path.cwd().parents and Path("/input") in Path(__file__).resolve().parents):
    raise SystemExit("disposable builder required")
for name, want in [
    ("arch/arm64/boot/Image", "e31e23fbce46f9c3841ffeeb180313751f2a111119d88b4d8581069972e1be41"),
    (".config", "720e55ec23bd89d3597fb6a3927bbb5894f6853b2b5c448f2930b4771ffc41c4"),
    ("System.map", "34b779a08d8dc856ba1960eaca418f33774dc9f66b020a104fd12ee14cdc8b08"),
    ("init/Makefile", "5b2901319010119120267b9fc0630ad8c5064440f935aa6ab0d425c61e2f209f"),
    (main, "add1535d7a86bb6cbed8dbc9b39c89c3388454a3fce632fddb6af98e10cb33cf"),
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


edit("init/Makefile", "KBUILD_BUILD_VERSION := M23", "KBUILD_BUILD_VERSION := M24")
edit(main, 'pr_info("M23 ', 'pr_info("M24 ', 7)
edit(main, "a[7], a[8],", "a[7] & 0xffffffffULL, a[8],")
end = "info >> 31);"
edit(main, end, end + '\n\tpr_info("M24 preload=%03x\\n", (u32)(a[7] >> 32));')
