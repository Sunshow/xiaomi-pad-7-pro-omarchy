# SPDX-License-Identifier: MIT
"""Embed the pinned compressed #M30. Test images never replace the board DT."""
from hashlib import sha256
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import zlib

from pack import require
from pack_m21 import EMPTY, checked
from compress30 import kernel

VECTORS = {
    "board": (40284484, "d441d8b0ce2575af5e1a7156f816763c244784f9dc4b7a7e4cbac88ea913d565"),
    "el1": (40269568, "5db95f463bbdf822c332bcdb4356eba2ae4a9b46ff57c4078a95e1aad10ae774"),
    "el2": (40269566, "54ddf4f01cd591c5423d482c542afb019126b69a704c136dfd253939d62c566c"),
}


def wrap(level):
    raw = kernel(level)
    z = checked(Path("linux-" + level + ".z").read_bytes(), *VECTORS[level])
    inc = "/project/Mu_Basecore/MdePkg/Include"
    with TemporaryDirectory() as tmp:
        wd = Path(tmp)
        (wd/"linux.z").write_bytes(z)
        loader = Path("loader.c").read_bytes()
        require(sha256(loader).hexdigest() ==
                "65fbc20b43652f3f376fe760da94a1e9ff6adb9b4005455962c10695d7598b72", "base loader")
        require(loader.count(b"0x1d59040U") == 1 and raw.index(EMPTY) == 0x1d58040, "report")
        (wd/"loader.c").write_bytes(loader.replace(b"0x1d59040U", b"0x1d58040U"))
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
