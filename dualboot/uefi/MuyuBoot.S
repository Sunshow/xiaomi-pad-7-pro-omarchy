/* SPDX-License-Identifier: MIT
 * Arm64 Android v4 kernel entry, specific to the 8 GiB muyu test build.
 * Layout: this stub, 3 MiB FD, raw FAT16, appended DTB.
 * No UFS or PMIC I/O. Preserve x0 for the firmware.
 */
.text
.balign 16
start:
    b       enter
    nop
    .quad   0x80000
    .quad   0                       /* image_size, supplied by pack.py */
    .quad   0
    .quad   0,0,0
    .ascii  "ARM\x64"
    .long   0
enter:
    adr     x1, payload
    adr     x2, start
    ldr     x3, [x2, #16]
    sub     x4, x1, x2
    sub     x3, x3, x4
    sub     x3, x3, #0x300, lsl #12
    mov     x4, #0x3cd0000
    cmp     x3, x4
    b.ne    invalid
    add     x4, x1, #0x300, lsl #12
    ldrh    w5, [x4, #510]
    mov     w6, #0xaa55
    cmp     w5, w6
    b.ne    invalid
    ldr     w5, [x4, #32]
    cmp     x5, x3, lsr #9
    b.ne    invalid
    /* Neither destination can overwrite the running image. */
    add     x7, x4, x3
    mov     x8, #0xb0000000
    cmp     x7, x8
    b.ls    safe
    mov     x8, #0xcc000000
    cmp     x2, x8
    b.lo    invalid
safe:
    mov     x9, #0xc8000000
    mov     x10, x9
    mov     x11, x3
    bl      copy
    ldr     x12, =0xb00ff000
    ldr     x13, =0x314b44524e584e55
    stp     x13, x9, [x12]
    str     x3, [x12, #16]
    dc      cvac, x12
    mov     x4, x1
    mov     x9, #0xb0100000
    mov     x10, x9
    mov     x11, #0x300000
    bl      copy
    dsb     sy
    ic      iallu
    dsb     sy
    isb
    br      x9
copy:
    ldp     x5, x6, [x4], #16
    stp     x5, x6, [x10], #16
    subs    x11, x11, #16
    b.ne    copy
    mrs     x5, ctr_el0
    ubfx    x5, x5, #16, #4
    mov     x6, #4
    lsl     x6, x6, x5
    mov     x7, x9
1:  dc      cvac, x7
    add     x7, x7, x6
    cmp     x7, x10
    b.lo    1b
    ret
invalid:
    wfe
    b       invalid
.ltorg
.balign 16
payload:
