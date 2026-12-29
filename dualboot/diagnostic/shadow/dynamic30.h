/* SPDX-License-Identifier: GPL-2.0-only */
/* Bound inspection to the existing validated tree. A range intersection is
 * conservative. This is not an allocation or an assertion of ownership. */
static void md_request(const void *tree, int node, u64 bytes, u64 *stats)
{
    int n;
    const u8 *p = fdt_getprop(tree, node, "alignment", &n);
    u64 align = 1;
    unsigned has = 0, hit = 0, full = 0, bad = !bytes;

    if (p) {
        if (n != 8)
            bad = 1;
        else
            align = mw_read64(p);
        if (!align || (align & (align - 1)))
            bad = 1;
    } else if (n != -FDT_ERR_NOTFOUND) {
        bad = 1;
    }
    if (fdt_getprop(tree, node, "no-map", &n))
        stats[1]++;
    if (fdt_getprop(tree, node, "reusable", &n))
        stats[1] += 1ULL << 16;
    if (fdt_getprop(tree, node, "linux,cma-default", &n))
        stats[1] += 1ULL << 32;
    p = fdt_getprop(tree, node, "alloc-ranges", &n);
    if (!p && n == -FDT_ERR_NOTFOUND) {
        stats[0]++;
        stats[2] += bytes;
    } else if (!p || n <= 0 || n % 16 || n > 4096) {
        bad = 1;
    } else {
        stats[0] += 1ULL << 16;
        for (int off = 0; off < n; off += 16) {
            u64 base = mw_read64(p + off), size = mw_read64(p + off + 8);
            if (!size || size > U64_MAX - base) {
                bad = 1;
                continue;
            }
            if (size >= bytes) {
                has = 1;
                hit |= mw_intersect(base, base + size, &full);
            }
        }
        if (!has)
            bad = 1;
        for (unsigned i = 0; i < 4; ++i)
            if (hit & (1U << i))
                stats[3] += 1ULL << (16 * i);
    }
    if (bad)
        stats[0] += 1ULL << 32;
    if (align > stats[4])
        stats[4] = align;
    if (bytes > stats[5])
        stats[5] = bytes;
}
