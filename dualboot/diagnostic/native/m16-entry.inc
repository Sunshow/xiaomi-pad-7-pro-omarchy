/* SPDX-License-Identifier: GPL-2.0-only */
/* After preserve_boot_args, x19 and x21 remain live. No stack, no calls
 * except the same invalidation used by preserve_boot_args. */
	cbnz	x19, .Lmuyu_done
	adrp	x4, _text
	adr_l	x0, muyu_physical
	add	x5, x4, #(MUYU_SYS >> 12), lsl #12
	add	x5, x5, #(MUYU_SYS & 0xfff)
	add	x6, x4, #(MUYU_KFS >> 12), lsl #12
	add	x6, x6, #(MUYU_KFS & 0xfff)
	ldp	x7, x8, [x5]
	ldr	x9, [x5, #16]
	stp	x7, x8, [x0]
	str	x9, [x0, #16]
	ldp	x7, x8, [x6]
	ldr	x9, [x6, #16]
	stp	x7, x8, [x0, #24]
	str	x9, [x0, #40]
	mov	w7, #MUYU_VALID
	str	w7, [x0, #48]
	str	x4, [x0, #56]
	dmb	sy
	add	x1, x0, #2048
	bl	dcache_inval_poc
.Lmuyu_done:
