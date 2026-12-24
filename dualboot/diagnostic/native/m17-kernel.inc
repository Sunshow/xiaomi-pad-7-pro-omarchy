// SPDX-License-Identifier: GPL-2.0-only
#include <asm/memory.h>
#include <asm/sections.h>
#include <asm/m17-window.h>

struct muyu_reference muyu_table __initdata = {
#include <asm/m17-reference.inc>
};
struct muyu_history muyu_record __initdata = { .magic = MUYU_VALID };

union muyu_entry_capture {
	struct muyu_sample data;
	u8 isolated[2048];
};
union muyu_entry_capture muyu_physical __initdata __aligned(2048);
static struct muyu_sample muyu_first __initdata;

static __init noinline void muyu_now(struct muyu_sample *s)
{
	muyu_scan(s, (unsigned long)_text, __pa_symbol(_text), true);
}

static __init noinline void muyu_check(unsigned int stage, const struct muyu_sample *s)
{
	const u32 *w = s->words;

	if (s->valid != MUYU_VALID || !s->base ||
	    (stage && s->base != __pa_symbol(_text)) || s->count > MUYU_BLOCKS ||
	    (s->count && (s->last >= MUYU_BLOCKS || s->first > s->last ||
			  s->count > s->last - s->first + 1))) {
		pr_warn("M17 L%u incomplete record\n", stage);
		panic("inconsistent handoff sample");
	}
	if (s->count) {
		u32 a = MUYU_REGION + 64 * s->first;
		u32 b = MUYU_REGION + 64 * s->last;

		pr_warn("M17 D%u blocks=%u first=%06x last=%06x sum=%016llx\n",
			stage, s->count, a, b, s->observed);
		pr_warn("M17 !+%06X..%06X N%04u\n", a, b, s->count);
		for (unsigned int i = 0; i < 16; i += 4)
			pr_warn("+%06x %08x %08x %08x %08x\n", a + i * 4,
				w[i], w[i + 1], w[i + 2], w[i + 3]);
		panic("handoff block differs from the build");
	}
}

static __init noinline void muyu_watch(unsigned int stage)
{
	struct muyu_sample s;

	BUILD_BUG_ON(offsetof(struct muyu_sample, valid) != 8);
	BUILD_BUG_ON(offsetof(struct muyu_sample, first) != 16);
	BUILD_BUG_ON(offsetof(struct muyu_sample, observed) != 24);
	BUILD_BUG_ON(offsetof(struct muyu_sample, words) != 32);
	BUILD_BUG_ON(sizeof(s) != 96 || sizeof(muyu_table) != 18432);
	BUILD_BUG_ON(sizeof(muyu_physical) != 2048 || (MUYU_REGION & 4095));
	muyu_now(&s);
	if (stage == 5) {
		pr_warn("M17 @S%08llX T%08llX\n", muyu_record.efi[0].base, s.base);
		for (unsigned int i = 0; i < 3; ++i)
			muyu_check(i, &muyu_record.efi[i]);
		muyu_check(3, &muyu_physical.data);
		muyu_check(4, &muyu_first);
	}
	muyu_check(stage, &s);
	pr_warn("M17 W%u block checks passed\n", stage);
}
