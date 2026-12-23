/* SPDX-License-Identifier: MIT
 * QEMU virt only. Enter the unmodified #M7 EFI diagnostic function with a
 * synthetic GOP. No UEFI services other than LocateProtocol are supplied.
 */
.text
.global start
start:
    mov x0, #0x91000000
    mov sp, x0
    adr x0, system
    ldr x1, =0xab5b8990
    str x0, [x1]
    mov w20, #1
    mov x21, #0xd0000000
    ldr x22, =0xa9ce7938
again:
    mov w0, w20
    blr x22
    ldr x0, =(0xe3940000 + (728*3200+1120)*4)
    mov x1, x21
    mov w2, #680
row:
    mov w3, #240
column:
    ldp x4, x5, [x0], #16
    stp x4, x5, [x1], #16
    subs w3, w3, #1
    b.ne column
    mov x3, #8960
    add x0, x0, x3
    subs w2, w2, #1
    b.ne row
    add x21, x21, #0x300, lsl #12
    add w20, w20, #1
    cmp w20, #6
    b.ne again

    /* Reject wrong geometry, size, stride, pixel format and address. */
    adr x23, mode
    adr x24, info
    mov w0, #1024
    str w0, [x24,#4]
    bl check_null
    mov w0, #3200
    str w0, [x24,#4]
    mov w0, #3201
    str w0, [x24,#32]
    bl check_null
    mov w0, #3200
    str w0, [x24,#32]
    str wzr, [x24,#12]
    bl check_null
    mov w0, #1
    str w0, [x24,#12]
    str xzr, [x23,#32]
    bl check_null
    ldr x0, =(3200*2136*4)
    str x0, [x23,#32]
    mov x0, #0xe3950000
    str x0, [x23,#24]
    bl check_null
    adr x0, count
    ldr w1, [x0]
    cmp w1, #8
    b.ne failed
    mov w0, #0x4507
    b halt
check_null:
    mov x25, x30
    mov w0, #1
    blr x22
    ldr x0, =0xab5b8960
    ldr x0, [x0]
    cbnz x0, failed
    br x25
failed:
    mov w0, #0xf00
halt:
    b halt
locate:
    adr x3, gop
    str x3, [x2]
    adr x3, count
    ldr w4, [x3]
    add w4, w4, #1
    str w4, [x3]
    mov x0, #0
    ret
.balign 8
count: .quad 0
system: .space 96
    .quad 0x90000000+(bs-start)
bs: .space 320
    .quad 0x90000000+(locate-start)
gop: .space 24
    .quad 0x90000000+(mode-start)
mode: .long 1,0
    .quad 0x90000000+(info-start),36,0xe3940000,(3200*2136*4)
info: .long 0,3200,2136,1,0,0,0,0,3200
.ltorg
