# SPDX-License-Identifier: MIT
"""Embed the pinned compressed #M36. Test images never replace the board DT."""
from hashlib import sha256
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import zlib

from pack import require
from pack_m21 import EMPTY, checked
from compress36 import kernel

VECTORS = {
    "board": (40284562, "34e93ebfac0d6f4bef4f4499eb2d8bdd59a054b9f3aec3847b1ddae15f9383bf"),
    "el1": (40270360, "3c2e9973c9ddfdd728a3c56b87d9b42f8db1cc2c14c9412842f0d4d80d2924bd"),
    "el2": (40270381, "d99d28a4518ddae1cb5fef173134b55db8fc956dbfdf4b49c9c3d4fa8060637f"),
}


def objects():
    objs = sorted(Path("dt-lib").glob("*.o")) + [Path(s+".o") for s in ("display36", "zero", "fdt_rw")]
    sums = []
    for p in objs:
        raw = p.read_bytes()
        require(raw[:2] == b"\x64\xaa", "COFF")
        body = raw[:4]+bytes(4)+raw[8:]
        sums.append(f"{sha256(body).hexdigest()}  {p}\n")
    require(sha256("".join(sums).encode()).hexdigest() ==
            "8f1419ac5e93158999e11d1ed0545a3e03a2946dd927bcf921f804572cc3a6b6", "objects")
    return [p.resolve() for p in objs]


def instrument(probe):
    text = probe.decode()
    text = text.replace("static UINT64 trial31", '#include "efi_view36.h"\nstatic UINT64 trial31')
    old = "    UINT64 state = 1;"
    here = "        if (crc31(bs, (VOID *)VM31_ORIG_DT, VM31_DT, cdt) &&"
    require(text.count(old) == text.count(here) == 1, "probe marks")
    text = text.replace(old, old+"\n    for (UINTN i = 0; i < 18; ++i) rehearsal[i] = 0;")
    text = text.replace(here, """        if (state == 0x7fff && reserved31(bs)) {
            const UINT8 *p = (const UINT8 *)VM31_ORIG_RD;
            unsigned parts = crc31(bs, p, 20026575, 0x458cb6d8U);
            if (crc31(bs, p + 20026575, 2307770, 0xf686d27fU)) parts |= 2;
            if (crc31(bs, p + 22336719, 205, 0x5d186de7U)) parts |= 4;
            if (crc31(bs, (VOID *)view36, 470364U, 0x8a6de0c7U))
                rehearsal[17] = 8;
            display36((VOID *)VM31_ORIG_DT, VM31_DT, (VOID *)loc[2], 0x200000,
                       p, (UINT8 *)loc[1], VM31_RD, parts, rehearsal);
            rehearsal[12] = efi_view35(bs, &rehearsal[16]);
            EFI_GUID guid = EFI_GRAPHICS_OUTPUT_PROTOCOL_GUID;
            EFI_GRAPHICS_OUTPUT_PROTOCOL *gop = NULL;
            if (bs->LocateProtocol(&guid, NULL, (VOID **)&gop)==EFI_SUCCESS &&
                gop && gop->Mode && gop->Mode->Info &&
                gop->Mode->SizeOfInfo>=sizeof(*gop->Mode->Info)) {
                EFI_GRAPHICS_OUTPUT_MODE_INFORMATION *info=gop->Mode->Info;
                rehearsal[7] |= 256;
                if (gop->Mode->FrameBufferBase==0xe3940000ULL &&
                    gop->Mode->FrameBufferSize==3200*2136*4) rehearsal[7] |= 512;
                if (info->HorizontalResolution==3200 && info->VerticalResolution==2136 &&
                    info->PixelsPerScanLine==3200 &&
                    info->PixelFormat==PixelBlueGreenRedReserved8BitPerColor) rehearsal[7] |= 1024;
            }
            if (crc31(bs, (VOID *)loc[1], VM31_RD, crd))
                rehearsal[0] |= 1ULL << 16;
        }
"""+here)
    return """#include <Protocol/GraphicsOutput.h>
extern const UINT8 view36[];
extern void display36(const VOID *, unsigned, VOID *, unsigned, const UINT8 *, UINT8 *,
                       unsigned, unsigned, UINT64 *);
static UINT64 rehearsal[18];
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
        (wd/"efi_view36.h").write_bytes(Path("efi_view36.h").read_bytes())
        (wd/"placement.h").write_text(instrument(probe))
        code = loader.decode().replace("0x1d59040U", "0x1d58040U")
        code = code.replace("EFI_STATUS EFIAPI Launch", '#include "placement.h"\nEFI_STATUS EFIAPI Launch')
        point = "    status = bs->AllocatePool(EfiLoaderData, size, (VOID **)&image);"
        code = code.replace(point, "    UINT64 result = trial31(bs, decoder);\n"+point)
        point = "    status = bs->LoadImage(FALSE, parent, NULL, image, size, &child);"
        code = code.replace(point, """    if (slot[143]) goto done;
    slot[143] = result;
    for (UINTN i = 0; i < 18; ++i) {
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
    dry = checked(Path("view36.lz4").read_bytes(), 470364, "7cd45536a3eba4ef8b5ba36aca8dc11a4497975d40080cf3c203f8c00cbdf97f")
    require(app.count(dry)==1, "no alternate test archive")
    return app


if __name__ == "__main__":
    for level in VECTORS:
        with Path("loader-" + level + ".efi").open("xb") as out:
            out.write(wrap(level))
