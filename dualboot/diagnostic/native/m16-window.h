/* SPDX-License-Identifier: GPL-2.0-only */
/* Diagnostic build only. Verify both linked windows before packaging. */
#ifndef MUYU_M16_WINDOW_H
#define MUYU_M16_WINDOW_H

#define MUYU_SYS 0x3ffb88
#define MUYU_KFS 0x403918
#define MUYU_VALID 0x4d16

#ifndef __ASSEMBLER__
struct muyu_sample {
	u32 words[12];
	u32 valid;
	u32 unused;
	u64 base;
};

struct muyu_history {
	u64 magic;
	struct muyu_sample efi[3];
};

extern struct muyu_history muyu_record;

static inline void muyu_read(struct muyu_sample *out, unsigned long image,
			     unsigned long base)
{
	const u32 *a = (const u32 *)(image + MUYU_SYS);
	const u32 *b = (const u32 *)(image + MUYU_KFS);

	for (unsigned int i = 0; i < 6; ++i) {
		out->words[i] = READ_ONCE(a[i]);
		out->words[i + 6] = READ_ONCE(b[i]);
	}
	out->base = base;
	out->valid = MUYU_VALID;
}
#endif
#endif
