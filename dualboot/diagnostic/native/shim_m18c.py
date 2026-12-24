# SPDX-License-Identifier: MIT
"""One-variable FAT destination cache experiment on an isolated #M18 shim."""
from hashlib import sha256
from pathlib import Path

PINS = {
    "MuyuBoot.S": "c8a40a94d248ab781f137afb66548e4f4ec2fa0bd33af95bda529a29e788b202",
    "MuyuBoot.bin": "393d2a039c4d5a9eba2478bc24c83ae77451e2894b5fc66e1a7f671366706686",
    "inspect.c": "642452feabfbcf6f8ecc8526161c29a1d60fa63fb5c1f2679ef1bcc8627aa2c1",
    "shim.ld": "4e43bd6cb97bab91ab0678a2e4928fc63941ab4bee1dc6f42693d498ec8192e7",
}

# Keep all existing code, data, stack top, FD and FAT positions. Use the
# padding at the end of the stub for just this one extra routine. The FAT
# call passes its checked [x9, x9+x11) extent. The FD call is unchanged.
PREPARE = """
.section .fat_prepare,"ax"
.balign 4
prepare_fat:
    dsb     sy
    mrs     x5, ctr_el0
    ubfx    x5, x5, #16, #4
    // Both endpoints are 64 KiB aligned. The maximum allowed stride is
    // 4 << 14. Never maintain a partial line outside our FAT reservation.
    cmp     x5, #14
    b.hi    invalid
    mov     x6, #4
    lsl     x6, x6, x5
    mov     x7, x9
    add     x8, x9, x11
1:  dc      civac, x7
    add     x7, x7, x6
    cmp     x7, x8
    b.lo    1b
    dsb     sy
    b       copy
"""


def main():
    if not Path("/.dockerenv").exists():
        raise SystemExit("use a disposable container")
    for name, digest in PINS.items():
        if sha256(Path(name).read_bytes()).hexdigest() != digest:
            raise SystemExit("expected #M18 input: " + name)
    src = Path("MuyuBoot.S")
    ld = Path("shim.ld")
    asm, link = src.read_text(), ld.read_text()
    call = "    mov     x11, x3\n    bl      copy\n"
    end = "        code_end = .;"
    if asm.count(call) != 1 or link.count(end) != 1:
        raise SystemExit("unexpected FAT copy or linker layout")
    asm = asm.replace(call, call.replace("bl      copy", "bl      prepare_fat"))
    link = link.replace(end, "        KEEP(*(.fat_prepare))\n" + end)
    src.write_text(asm + PREPARE)
    ld.write_text(link)


if __name__ == "__main__":
    main()
