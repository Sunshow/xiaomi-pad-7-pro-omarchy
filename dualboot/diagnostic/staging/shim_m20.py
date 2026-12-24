# SPDX-License-Identifier: MIT
"""Insert a read-only probe and forward its small summary via our RAM disk."""
from pathlib import Path
from hashlib import sha256

for name, want in [
    ("Entry19.S", "705a782eb5655a470df84bb0b9c4051b5b9929a7d7d05c04dd6150c65596e0e6"),
    ("inspect.c", "30be2697bf7addf50b6c5925dca359ee073efa70d37fdc222be050131f9910c7"),
    ("runtime.c", "56c578764e932a81a2adc07442ddbf41fb7bd11685dcf79c1221325008ae2bd3"),
    ("shim.ld", "9d529d66c1d7afe13e5a5e6e86c37fc1f94de01aedcb53993f8ee33a19c4de88"),
]:
    if sha256(Path(name).read_bytes()).hexdigest() != want:
        raise ValueError(name)
s = Path("Entry19.S").read_text()
s = s.replace(".text\n", '.section .text.entry,"ax"\n', 2)
s = s.replace("\nstart:", "\n.global start\nstart:")
s = s.replace(".org 0x62c0, 0\npayload:\n", ".extern payload\n")
s = s.replace("safe:\n", """safe:
    mov     x19, x0
    mov     x20, sp
    mov     x21, x1
    mov     x22, x3
    mov     x23, x4
    sub     x24, x1, #192
    mov     sp, x24
    mov     x1, x2
    ldr     x2, [x1, #16]
    mov     x3, x24
    bl      probe
    mov     sp, x20
    mov     x0, x19
    mov     x1, x21
    mov     x3, x22
    mov     x4, x23
""")
s = s.replace("    bl      prepare_fat\n", """    bl      prepare_fat
    // Patch only words 1..15 of the checked #M20 marker in the copied FAT.
    // Keep the entire source disk and both Android inputs untouched.
    dsb     sy
    ldr     x10, =0xc9d7e840
    ldr     x5, =0x303259554d55594d
    ldr     x7, [x10]
    cmp     x7, x5
    b.ne    skip_report
    mov     x8, #8
2:  ldr     x7, [x10, x8]
    cbnz    x7, skip_report
    add     x8, x8, #8
    cmp     x8, #192
    b.lo    2b
    mov     x8, #8
3:  ldr     x7, [x24, x8]
    str     x7, [x10, x8]
    add     x8, x8, #8
    cmp     x8, #128
    b.lo    3b
    // x6 is the cache stride from copy. Align down even for lines >64 B.
    sub     x7, x6, #1
    bic     x7, x10, x7
    add     x8, x10, #128
4:  dc      cvac, x7
    add     x7, x7, x6
    cmp     x7, x8
    b.lo    4b
    dsb     sy
skip_report:
""")
if s.count("bl      probe") != 1 or s.count("skip_report:") != 1 or ".org" in s:
    raise ValueError("entry change")
Path("Entry20.S").write_text(s)
Path("layout.ld").write_text(Path("shim.ld").read_text().replace(
    "payload = .;", ". = 0x8000;\n        payload = .;").replace("<= 0x18000", "== 0x8000"))
