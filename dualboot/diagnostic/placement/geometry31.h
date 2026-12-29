/* SPDX-License-Identifier: GPL-2.0-only */
/* Match the anonymous request multiset, including the two equal-size
 * pairs. A match is not a prediction of physical allocation addresses. */
struct m31_rule { u32 bytes, align, flags, zone; };
static const struct m31_rule m31_rules[] = {
    { 0x2000000, 0x400000, 2, 0 },
    { 0x1800000, 0x400000, 2, 1 },
    { 0x400000, 0x400000, 2, 0 },
    { 0x2000000, 0x400000, 6, 0 },
    { 0xc00000, 0x400000, 2, 0 },
    { 0x2800000, 0x400000, 2, 0 },
    { 0x1800000, 0x400000, 2, 0 },
    { 0x3400000, 0x400000, 2, 0 },
    { 0x1000, 0x1, 1, 2 },
    { 0xa400000, 0x400000, 2, 0 },
    { 0x1000000, 0x1, 2, 0 },
    { 0x400000, 0x400000, 2, 0 },
};

static void m31_match(const void *tree, int node, u64 size, u64 *mask)
{
    int n;
    const u8 *p = fdt_getprop(tree, node, "alignment", &n);
    u64 align = 1, low, span;
    u32 features = 0, zone;

    if (p && n == 8)
        align = mw_read64(p);
    else if (p || n != -FDT_ERR_NOTFOUND)
        goto mismatch;
    for (int k = 0; k < 3; ++k) {
        const char *name = !k ? "no-map" : (k == 1 ? "reusable" : "linux,cma-default");
        p = fdt_getprop(tree, node, name, &n);
        if (p && !n)
            features |= 1U << k;
        else if (p || n != -FDT_ERR_NOTFOUND)
            goto mismatch;
    }
    p = fdt_getprop(tree, node, "alloc-ranges", &n);
    if (!p || n != 16)
        goto mismatch;
    low = mw_read64(p);
    span = mw_read64(p + 8);
    if (!low && span == 0xffffffffULL)
        zone = 0;
    else if (low == 0x100000000ULL && span == 0xfffffffeffffffffULL)
        zone = 1;
    else if (!low && span == U64_MAX)
        zone = 2;
    else
        goto mismatch;
    for (u32 i = 0; i < 12; ++i) {
        const struct m31_rule *r = &m31_rules[i];

        if (!(*mask & (1U << i)) && r->bytes == size && r->align == align &&
            r->flags == features && r->zone == zone) {
            *mask |= 1U << i;
            return;
        }
    }
mismatch:
    *mask |= 0x1000;
}
