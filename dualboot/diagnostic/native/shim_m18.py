# SPDX-License-Identifier: MIT
"""Instrument the original RAM / 05 shim in a temporary, isolated build."""
from hashlib import sha256
from pathlib import Path

pins = {
    "MuyuBoot.S": "9057b2403adb6e5dd2a842a505fc984b47a5a368990f2f252b2b9b1ee6be82cd",
    "MuyuBoot.bin": "1c5570b88ef8b5678d4af58ebf9669ff449d7529c9cbd0d82a38162c404b4797",
    "inspect.c": "30be2697bf7addf50b6c5925dca359ee073efa70d37fdc222be050131f9910c7",
    "shim.ld": "9d529d66c1d7afe13e5a5e6e86c37fc1f94de01aedcb53993f8ee33a19c4de88",
}
if not Path("/.dockerenv").exists():
    raise SystemExit("use a disposable container")
for name, digest in pins.items():
    if sha256(Path(name).read_bytes()).hexdigest() != digest:
        raise SystemExit("unexpected RAM / 05 input: " + name)

asm = Path("MuyuBoot.S")
ld = Path("shim.ld")
inspect = Path("inspect.c")
source = asm.read_text()
# x19..x23 already preserve the five live values across diagnose(). Use
# the same private stack. The original FAT and FD addresses stay fixed.
source = source.replace("    bl      diagnose\n", """    bl      diagnose
    mov     x0, x23
    mov     x1, xzr
    bl      sample_path
""")
source = source.replace("    ldr     x12, =0xb00ff000", """    dsb     sy
    mov     sp, x21
    mov     x0, x9
    mov     x1, #1
    bl      sample_path
    cbz     x0, 2f
    dc      cvac, x0
    add     x0, x0, #16
    dc      cvac, x0
    dsb     sy
2:
    mov     sp, x20
    mov     x0, x19
    mov     x1, x21
    mov     x3, x22
    mov     x9, #0xc8000000
    ldr     x12, =0xb00ff000""")
script = ld.read_text().replace(". += 0x4000; /* private stack */",
                                "code_end = .;\n        . = 0x62c0;")
script = script.replace("SIZEOF(.stub) <= 0x18000", "SIZEOF(.stub) == 0x62c0 && code_end <= 0x32c0")
if source.count("bl      sample_path") != 2 or "code_end <=" not in script:
    raise SystemExit("unexpected hook points")
asm.write_text(source)
ld.write_text(script)
inspect.write_text(inspect.read_text() + "\n" + Path(__file__).with_name("m18-shim.inc").read_text())
