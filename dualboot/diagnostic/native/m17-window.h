/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef MUYU_M17_WINDOW_H
#define MUYU_M17_WINDOW_H

#define MUYU_REGION 0x3f8000
#define MUYU_BLOCKS 1024
#define MUYU_VALID 0x4d17

#ifndef __ASSEMBLER__
/* Mirror this layout in span_m17.py and m17-entry.inc. */
struct muyu_reference {
	u64 original[MUYU_BLOCKS];
	u64 stable[MUYU_BLOCKS];
	u16 skip[MUYU_BLOCKS];
};

struct muyu_sample {
	u64 base;
	u32 valid;
	u32 count;
	u32 first;
	u32 last;
	u64 observed;
	u32 words[16];
};

struct muyu_history {
	u64 magic;
	struct muyu_sample efi[3];
};

extern struct muyu_history muyu_record;
extern struct muyu_reference muyu_table;

/* Simple rolling checksum per block. Keep the actual reads from the first
 * differing block. Do not fetch a second time to populate the report.
 * EFI uses the unmasked reference, Linux allows linked patch sites only.
 */
static inline void muyu_scan(struct muyu_sample *out, unsigned long image,
			     unsigned long base, bool allow_patches)
{
	const u32 *p = (const u32 *)(image + MUYU_REGION);
	const u64 *expected = allow_patches ? muyu_table.stable : muyu_table.original;
	unsigned int n = 0;

	out->base = base;
	out->valid = 0;
	for (unsigned int i = 0; i < MUYU_BLOCKS; ++i) {
		u16 skip = allow_patches ? READ_ONCE(muyu_table.skip[i]) : 0;
		u64 sum = 0;

		for (unsigned int j = 0; j < 16; ++j) {
			u32 w = READ_ONCE(*p);
			++p;
			if (!n)
				out->words[j] = w;
			sum = sum * 65599 + ((skip & (1U << j)) ? 0 : w);
		}
		if (sum != READ_ONCE(expected[i])) {
			if (!n) {
				out->first = i;
				out->observed = sum;
			}
			out->last = i;
			++n;
		}
	}
	out->count = n;
	out->valid = MUYU_VALID;
}

static inline void muyu_read(struct muyu_sample *out, unsigned long image,
			     unsigned long base)
{
	muyu_scan(out, image, base, false);
}
#endif
#endif
