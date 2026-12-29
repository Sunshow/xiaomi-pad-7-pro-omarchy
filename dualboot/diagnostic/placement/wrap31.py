# SPDX-License-Identifier: MIT
"""Embed the pinned compressed #M31. Test images never replace the board DT."""
from hashlib import sha256
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import zlib

from pack import require
from pack_m21 import EMPTY, checked
from compress31 import kernel

VECTORS = {
    "board": (40284621, "87c41b2597b1d7b7d5bae5fb335a04688c8b6b741001611487095453c4e9e076"),
    "el1": (40270115, "01206ec5653a59759e3bfbf9002699a7115f55bce190e38599cc677951627778"),
    "el2": (40270101, "89b80d8aa99bb33c581c4ca42397c9ff64d175f047b15bc9f76094190bcc5c9a"),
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
        probe = Path("placement.h").read_bytes()
        require(sha256(probe).hexdigest() ==
                "0e4a3e427ae9d5ad5d1d0855acc22790f2478c0cdf37b71ffddc2e6960b6bfa8", "probe")
        sample = checked(Path("GKI.z").read_bytes(), 14774505,
                         "94fea6eba8152804c2ab93f7fbec44e0d81ea23198b8f1f95b679f0024f14130")
        (wd/"GKI.z").write_bytes(sample)
        (wd/"placement.h").write_bytes(probe)
        code = loader.decode().replace("0x1d59040U", "0x1d58040U")
        code = code.replace("EFI_STATUS EFIAPI Launch", '#include "placement.h"\nEFI_STATUS EFIAPI Launch')
        point = "    status = bs->AllocatePool(EfiLoaderData, size, (VOID **)&image);"
        code = code.replace(point, "    UINT64 result = trial31(bs, decoder);\n"+point)
        point = "    status = bs->LoadImage(FALSE, parent, NULL, image, size, &child);"
        code = code.replace(point, "    if (slot[143]) goto done;\n    slot[143] = result;\n"+point)
        require(code.count("trial31(") == code.count("slot[143] = result;") == 1 and
                code.count("->LoadImage(") == code.count("->StartImage(") == 1, "Linux only")
        (wd/"loader.c").write_text(code)
        flags = [f"-DPACK_SIZE={len(z)}U", f"-DPACK_CRC={zlib.crc32(z)}U", f"-DRAW_CRC={zlib.crc32(raw)}U"]
        subprocess.run(["clang", "--target=aarch64-windows-msvc", "-Oz", "-Wall", "-Wextra",
                        "-Werror", "-ffreestanding", "-fno-builtin", "-fshort-wchar", "-I"+inc,
                        "-I"+inc+"/AArch64", *flags, "-c", "loader.c", "-o", "loader.obj"], cwd=wd, check=True)
        subprocess.run(["lld-link", "/machine:arm64", "/subsystem:efi_application", "/entry:Launch",
                        "/timestamp:0", "/nodefaultlib", "/out:loader.efi", "loader.obj"], cwd=wd, check=True)
        app = (wd/"loader.efi").read_bytes()
    require(app.count(sample) == app.count(z) == app.count(EMPTY) == 1 and app.index(EMPTY) % 8 == 0 and
            app.index(EMPTY) >= max(app.index(z)+len(z), app.index(sample)+len(sample)), "PE layout")
    print(level, len(app), sha256(app).hexdigest(), hex(app.index(EMPTY)))
    return app


if __name__ == "__main__":
    for level in VECTORS:
        with Path("loader-" + level + ".efi").open("xb") as out:
            out.write(wrap(level))
