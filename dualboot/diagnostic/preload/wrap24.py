# SPDX-License-Identifier: MIT
"""Build #M24 with the audited #M23 launcher. Only Linux can be started."""
from hashlib import sha256
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import zlib

from pack import require
from pack_m21 import EMPTY, checked
from compress24 import kernel

VECTORS = {
    "board": (40269568, "86197fa364dc833d4f60484737aee1e4ef11a6286d081a7c83b351dd033146ca"),
    "el1": (40255405, "51c8cf61a95315807fca33b15d5b25b80c3aa6f033b3adf6c1cee125731b74cc"),
    "el2": (40255480, "0e5b9360a9f2c4747853175871f675cb1abc6e0ceae259cf965e638476bc3c59"),
}


def wrap(level):
    raw = kernel(level)
    z = checked(Path("linux-" + level + ".z").read_bytes(), *VECTORS[level])
    gki = checked(Path("GKI.z").read_bytes(), 14774505,
                  "94fea6eba8152804c2ab93f7fbec44e0d81ea23198b8f1f95b679f0024f14130")
    base = checked(Path("loader.c").read_bytes(), 2472,
                   "65fbc20b43652f3f376fe760da94a1e9ff6adb9b4005455962c10695d7598b72").decode()
    point = "    status = bs->LoadImage(FALSE, parent, NULL, image, size, &child);"
    require(base.count(point) == 1, "Linux launch")
    extra = """    if (slot[7] >> 32) goto done;
    slot[7] |= (UINT64)Probe(bs, decoder, parent) << 32;
"""
    code = base.replace("EFI_STATUS EFIAPI Launch", '#include "probe.h"\nEFI_STATUS EFIAPI Launch')
    code = code.replace(point, extra + point)
    inc = "/project/Mu_Basecore/MdePkg/Include"
    with TemporaryDirectory() as tmp:
        wd = Path(tmp)
        (wd/"linux.z").write_bytes(z)
        (wd/"GKI.z").write_bytes(gki)
        (wd/"probe.h").write_bytes(Path("probe.h").read_bytes())
        (wd/"loader.c").write_text(code)
        flags = [f"-DPACK_SIZE={len(z)}U", f"-DPACK_CRC={zlib.crc32(z)}U", f"-DRAW_CRC={zlib.crc32(raw)}U"]
        subprocess.run(["clang", "--target=aarch64-windows-msvc", "-Oz", "-Wall", "-Wextra",
                        "-Werror", "-ffreestanding", "-fno-builtin", "-fshort-wchar", "-I"+inc,
                        "-I"+inc+"/AArch64", *flags, "-c", "loader.c", "-o", "loader.obj"], cwd=wd, check=True)
        subprocess.run(["lld-link", "/machine:arm64", "/subsystem:efi_application", "/entry:Launch",
                        "/timestamp:0", "/nodefaultlib", "/out:loader.efi", "loader.obj"], cwd=wd, check=True)
        app = (wd/"loader.efi").read_bytes()
    require(app.count(gki) == app.count(z) == app.count(EMPTY) == 1 and app.index(EMPTY) % 8 == 0 and
            app.index(EMPTY) >= max(app.index(z)+len(z), app.index(gki)+len(gki)), "PE layout")
    print(level, len(app), sha256(app).hexdigest(), hex(app.index(EMPTY)))
    return app


if __name__ == "__main__":
    for level in VECTORS:
        with Path("loader-" + level + ".efi").open("xb") as out:
            out.write(wrap(level))
