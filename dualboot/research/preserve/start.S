/* SPDX-License-Identifier: MIT
 * QEMU virt only. x0 is a synthetic DTB. There is no Android boot header.
 * The runner halts at the first instruction of the emulated RAM / 05 FD.
 */
.section .text.entry, "ax"
.global start, rejected
start:
    adr x1, payload
    mov sp, x1
    bl stage
    cbz x0, rejected
    mov x1, #0xa8000000
    br x1
rejected:
    b rejected
