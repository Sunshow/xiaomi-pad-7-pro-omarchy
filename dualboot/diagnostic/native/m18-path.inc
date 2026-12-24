// SPDX-License-Identifier: GPL-2.0-only
/* Treat shim records as data only. Never dereference reported addresses. */
static __init noinline void muyu_path_report(u64 target)
{
	const struct muyu_path *p = muyu_record.path;

	BUILD_BUG_ON(offsetof(struct muyu_history, path) != 0x158);
	BUILD_BUG_ON(sizeof(struct muyu_path) != 32);
	for (unsigned int i = 0; i < 2; ++i) {
		const struct muyu_path *v = p + i;

		if (v->mark != 0x4d180000 + i || !v->image ||
		    (i && v->image != 0xc8026000) || v->count > MUYU_BLOCKS ||
		    (!v->count && (v->first || v->last || v->observed)) ||
		    (v->count && (v->last >= MUYU_BLOCKS || v->first > v->last ||
				  v->count > v->last - v->first + 1))) {
			pr_warn("M18 L%u missing shim report\n", i);
			panic("unverified shim path");
		}
	}
	pr_warn("M18 @R%04u C%04u S%08llX T%08llX\n",
		p[0].count, p[1].count, muyu_record.efi[0].base, target);
	for (unsigned int i = 0; i < 2; ++i) {
		const struct muyu_path *v = p + i;

		pr_warn("M18 %c image=%llx n=%u first=%06x last=%06x sum=%016llx\n",
			i ? 'C' : 'R', v->image, v->count,
			v->count ? MUYU_REGION + v->first * 64 : 0,
			v->count ? MUYU_REGION + v->last * 64 : 0, v->observed);
	}
}
