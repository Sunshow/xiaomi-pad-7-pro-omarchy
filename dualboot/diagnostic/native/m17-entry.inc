/* SPDX-License-Identifier: GPL-2.0-only */
/* After preserve_boot_args, MMU off. Preserve x19..x21, no stack, no
 * optional CPU features. Invalidate only the isolated result buffer. */
	cbnz	x19, .Lmuyu_done
	adrp	x4, _text
	adr_l	x0, muyu_physical
	str	x4, [x0]
	add	x5, x4, #(MUYU_REGION >> 12), lsl #12
	adr_l	x6, muyu_table
	mov	x7, xzr			// block number
	mov	x8, xzr			// differing blocks
	mov	x12, #63
	movk	x12, #1, lsl #16	// 65599
.Lmuyu_block:
	mov	x10, xzr
	add	x13, x0, #32
	mov	x11, #16
.Lmuyu_word:
	ldr	w9, [x5], #4
	cbnz	x8, .Lmuyu_sum
	str	w9, [x13], #4
.Lmuyu_sum:
	madd	x10, x10, x12, x9
	subs	x11, x11, #1
	b.ne	.Lmuyu_word
	ldr	x9, [x6], #8
	cmp	x9, x10
	b.eq	.Lmuyu_next
	cbnz	x8, .Lmuyu_last
	str	w7, [x0, #16]
	str	x10, [x0, #24]
.Lmuyu_last:
	str	w7, [x0, #20]
	add	x8, x8, #1
.Lmuyu_next:
	add	x7, x7, #1
	cmp	x7, #MUYU_BLOCKS
	b.ne	.Lmuyu_block
	str	w8, [x0, #12]
	mov	w7, #MUYU_VALID
	str	w7, [x0, #8]
	dmb	sy
	add	x1, x0, #2048
	bl	dcache_inval_poc
.Lmuyu_done:
