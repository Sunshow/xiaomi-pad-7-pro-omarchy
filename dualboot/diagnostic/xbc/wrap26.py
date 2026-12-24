# SPDX-License-Identifier: MIT
"""Embed the pinned compressed #M26. Test images never replace the board DT."""
from hashlib import sha256
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import zlib

from pack import require
from pack_m21 import EMPTY, checked
from compress26 import kernel

VECTORS = {
    "board": (40276846, "2c9898db1d20dcb1e2be9eb9baf0304f3ef5bcd37c49aa96cb3835183f2c12ac"),
    "el1": (40261465, "e149e24aaac01e011a253d9185ea24ff48c43aaeea288e59ac6c4a90662d4d0a"),
    "el2": (40261445, "aa3a7331fbd356ad68d4b1725be934159188e5981f6278038f54b86881ce294d"),
}


def wrap(level):
    raw = kernel(level)
    z = checked(Path("linux-" + level + ".z").read_bytes(), *VECTORS[level])
    inc = "/project/Mu_Basecore/MdePkg/Include"
    with TemporaryDirectory() as tmp:
        wd = Path(tmp)
        (wd/"linux.z").write_bytes(z)
        (wd/"loader.c").write_bytes(Path("loader.c").read_bytes())
        flags = [f"-DPACK_SIZE={len(z)}U", f"-DPACK_CRC={zlib.crc32(z)}U", f"-DRAW_CRC={zlib.crc32(raw)}U"]
        subprocess.run(["clang", "--target=aarch64-windows-msvc", "-Oz", "-Wall", "-Wextra",
                        "-Werror", "-ffreestanding", "-fno-builtin", "-fshort-wchar", "-I"+inc,
                        "-I"+inc+"/AArch64", *flags, "-c", "loader.c", "-o", "loader.obj"], cwd=wd, check=True)
        subprocess.run(["lld-link", "/machine:arm64", "/subsystem:efi_application", "/entry:Launch",
                        "/timestamp:0", "/nodefaultlib", "/out:loader.efi", "loader.obj"], cwd=wd, check=True)
        app = (wd/"loader.efi").read_bytes()
    require(app.count(z) == app.count(EMPTY) == 1 and app.index(EMPTY) % 8 == 0 and
            app.index(EMPTY) >= app.index(z)+len(z), "PE layout")
    print(level, len(app), sha256(app).hexdigest(), hex(app.index(EMPTY)))
    return app


if __name__ == "__main__":
    for level in VECTORS:
        with Path("loader-" + level + ".efi").open("xb") as out:
            out.write(wrap(level))
