# SPDX-License-Identifier: MIT
"""Embed the pinned compressed #M32. Test images never replace the board DT."""
from hashlib import sha256
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import zlib

from pack import require
from pack_m21 import EMPTY, checked
from compress32 import kernel

VECTORS = {
    "board": (40284616, "f8414e946a57fb6bcce46b9f8c2910eb33ebab46dbb78df97d382c77110493a4"),
    "el1": (40270154, "ea8e895482b77c54ca1974b6e2d979827e0059e8cecaf4fbb375cc7609b717df"),
    "el2": (40270138, "aaff2075ed3e86dd409333685217cff985b293e11eddc41279274ab4badb4bcd"),
}


def objects():
    objs = sorted(Path("dt-lib").glob("*.o")) + [Path(s+".o") for s in ("inspect32", "zero", "fdt_rw")]
    sums = []
    for p in objs:
        raw = p.read_bytes()
        require(raw[:2] == b"\x64\xaa", "COFF")
        body = raw[:4]+bytes(4)+raw[8:]
        sums.append(f"{sha256(body).hexdigest()}  {p}\n")
    require(sha256("".join(sums).encode()).hexdigest() ==
            "ecfef46f9b44ae5d156a615ea3ad657f077164c733670aed995ce250a8e69600", "objects")
    return [p.resolve() for p in objs]


def instrument(probe):
    text = probe.decode()
    old = "    UINT64 state = 1;"
    here = "        if (crc31(bs, (VOID *)VM31_ORIG_DT, VM31_DT, cdt) &&"
    require(text.count(old) == text.count(here) == 1, "probe marks")
    text = text.replace(old, old+"\n    for (UINTN i = 0; i < 4; ++i) rehearsal[i] = 0;")
    text = text.replace(here, """        if (state == 0x7fff && reserved31(bs)) {
            inspect32((VOID *)VM31_ORIG_DT, VM31_DT, (VOID *)loc[2], 0x200000, rehearsal);
            if (crc31(bs, (VOID *)loc[1], VM31_RD, crd))
                rehearsal[0] |= 1ULL << 16;
        }
"""+here)
    return """extern void inspect32(const VOID *, unsigned, VOID *, unsigned, UINT64 *);
static UINT64 rehearsal[4];
""" + text.replace("Never execute, register, retarget", "Never execute, register")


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
        (wd/"placement.h").write_text(instrument(probe))
        code = loader.decode().replace("0x1d59040U", "0x1d58040U")
        code = code.replace("EFI_STATUS EFIAPI Launch", '#include "placement.h"\nEFI_STATUS EFIAPI Launch')
        point = "    status = bs->AllocatePool(EfiLoaderData, size, (VOID **)&image);"
        code = code.replace(point, "    UINT64 result = trial31(bs, decoder);\n"+point)
        point = "    status = bs->LoadImage(FALSE, parent, NULL, image, size, &child);"
        code = code.replace(point, """    if (slot[143]) goto done;
    slot[143] = result;
    for (UINTN i = 0; i < 4; ++i) {
        if (slot[145+i]) goto done;
        slot[145+i] = rehearsal[i];
        rehearsal[i] = 0;
    }
"""+point)
        require(code.count("trial31(") == code.count("slot[143] = result;") == 1 and
                code.count("->LoadImage(") == code.count("->StartImage(") == 1, "Linux only")
        (wd/"loader.c").write_text(code)
        flags = [f"-DPACK_SIZE={len(z)}U", f"-DPACK_CRC={zlib.crc32(z)}U", f"-DRAW_CRC={zlib.crc32(raw)}U"]
        subprocess.run(["clang", "--target=aarch64-windows-msvc", "-Oz", "-Wall", "-Wextra",
                        "-Werror", "-ffreestanding", "-fno-builtin", "-fshort-wchar", "-I"+inc,
                        "-I"+inc+"/AArch64", *flags, "-c", "loader.c", "-o", "loader.obj"], cwd=wd, check=True)
        subprocess.run(["lld-link", "/machine:arm64", "/subsystem:efi_application", "/entry:Launch",
                        "/timestamp:0", "/nodefaultlib", "/out:loader.efi", "loader.obj", *objects()], cwd=wd, check=True)
        app = (wd/"loader.efi").read_bytes()
    require(app.count(sample) == app.count(z) == app.count(EMPTY) == 1 and app.index(EMPTY) % 8 == 0 and
            app.index(EMPTY) >= max(app.index(z)+len(z), app.index(sample)+len(sample)), "PE layout")
    print(level, len(app), sha256(app).hexdigest(), hex(app.index(EMPTY)))
    return app


if __name__ == "__main__":
    for level in VECTORS:
        with Path("loader-" + level + ".efi").open("xb") as out:
            out.write(wrap(level))
