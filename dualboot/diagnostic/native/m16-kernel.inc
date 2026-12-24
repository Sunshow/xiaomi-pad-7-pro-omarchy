// SPDX-License-Identifier: GPL-2.0-only
#include <asm/memory.h>
#include <asm/sections.h>
#include <asm/m16-window.h>

struct muyu_history muyu_record __initdata = { .magic = MUYU_VALID };

/* No dirty data may share the area invalidated by the MMU-off probe. */
union muyu_entry_capture {
	struct muyu_sample data;
	u8 isolated[2048];
};
union muyu_entry_capture muyu_physical __initdata __aligned(2048);
static struct muyu_sample muyu_first __initdata;

static __init noinline void muyu_now(struct muyu_sample *s)
{
	muyu_read(s, (unsigned long)_text, __pa_symbol(_text));
}

static __init noinline void muyu_check(unsigned int stage, const struct muyu_sample *s)
{
	static const u32 expect[12] __initconst = {
		0x2a0003e3, 0xf9400f62, 0xeb16005f, 0x54000c20, 0xeb19005f, 0x54000280,
		0xd65f03c0, 0xd503233f, 0xa9be7bfd, 0x910003fd, 0xa90153f3, 0xaa0103f3,
	};
	unsigned int mask = 0;

	if (s->valid != MUYU_VALID || !s->base ||
	    (stage && s->base != __pa_symbol(_text))) {
		pr_warn("M16 L%u missing or inconsistent sample\n", stage);
		panic("incomplete handoff record");
	}
	for (unsigned int i = 0; i < ARRAY_SIZE(expect); ++i)
		if (s->words[i] != expect[i])
			mask |= BIT(i);
	if (mask) {
		pr_warn("M16 D%u mask=%03x base=%llx\n", stage, mask, s->base);
		pr_warn("sysctl %08x %08x %08x %08x %08x %08x\n",
			s->words[0], s->words[1], s->words[2],
			s->words[3], s->words[4], s->words[5]);
		pr_warn("kernfs %08x %08x %08x %08x %08x %08x\n",
			s->words[6], s->words[7], s->words[8],
			s->words[9], s->words[10], s->words[11]);
		panic("handoff sample differs from the build");
	}
}

static __init noinline void muyu_watch(unsigned int stage)
{
	struct muyu_sample s;

	BUILD_BUG_ON(offsetof(struct muyu_sample, valid) != 48);
	BUILD_BUG_ON(offsetof(struct muyu_sample, base) != 56);
	BUILD_BUG_ON(sizeof(muyu_physical) != 2048);
	muyu_now(&s);
	if (stage == 5) {
		pr_warn("M16 source=%llx target=%llx\n",
			muyu_record.efi[0].base, s.base);
		for (unsigned int i = 0; i < 3; ++i)
			muyu_check(i, &muyu_record.efi[i]);
		muyu_check(3, &muyu_physical.data);
		muyu_check(4, &muyu_first);
	}
	muyu_check(stage, &s);
	pr_warn("M16 W%u sysctl+kernfs match\n", stage);
}
