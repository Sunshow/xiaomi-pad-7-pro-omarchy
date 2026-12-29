# SPDX-License-Identifier: MIT
"""Embed the pinned compressed #M29. Test images never replace the board DT."""
from hashlib import sha256
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import zlib

from pack import require
from pack_m21 import EMPTY, checked
from compress29 import kernel

VECTORS = {
    "board": (40282800, "3335b51a172ac81524d43cac52792ab6b441a6f67effd35a7f6d857b0a1ffe37"),
    "el1": (40268380, "8cf65abacd0eacfe0537c56b79753d4e790297dc448ae1a763c71fdadc636162"),
    "el2": (40268413, "f310c3ef22dbdfdba0de0c4566dc22836d2a85a572ec1798cd1b4a1836738dfe"),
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
