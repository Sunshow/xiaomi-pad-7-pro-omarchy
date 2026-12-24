# SPDX-License-Identifier: MIT
"""RAM / 04 entry + the #M18-C FAT cache maintenance, no display probes."""
from hashlib import sha256
from pathlib import Path

SOURCE = "b3969f9b2c3091409cf49035eb059581c8a1ff599fea69f87536732c37d2e021"
CACHE = "387dc8bb567df0265586d0655e7f8de780f4b3da8dce1de0ce981caeeda0f5c0"


def main():
    original = Path("MuyuBoot.S").read_bytes()
    if (not Path("/.dockerenv").exists() or sha256(original).hexdigest() != SOURCE or
            sha256(Path("shim_m18c.py").read_bytes()).hexdigest() != CACHE):
        raise SystemExit("use the RAM / 04 source and #M18-C routine in a disposable copy")
    from shim_m18c import PREPARE

    # The original copy label and the local back branches stay in .text.
    # Retain the size of the last working stub so the FD and disk start at
    # the same addresses in the downloaded image. The rest is zero padding.
    asm = original.decode()
    call = "    mov     x11, x3\n    bl      copy\n"
    prepare = PREPARE.replace('.section .fat_prepare,"ax"', ".text")
    if (asm.count(call) != 1 or asm.count("invalid:\n") != 1 or
            not asm.endswith("payload:\n") or prepare.count(".text") != 1):
        raise SystemExit("unexpected entry layout")
    asm = asm.replace(call, call.replace("bl      copy", "bl      prepare_fat"))
    asm = asm.replace("invalid:\n", prepare + "invalid:\n")
    asm = asm.replace("payload:\n", ".org 0x62c0, 0\npayload:\n")
    with Path("Entry19.S").open("x") as out:
        out.write(asm)


if __name__ == "__main__":
    main()
