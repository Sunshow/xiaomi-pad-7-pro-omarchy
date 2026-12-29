// SPDX-License-Identifier: MIT
// Linux-only rehearsal on data buffers. No EFI or storage API. No OS handoff.
// The caller owns the full 2 MiB scratch buffer, and rechecks both originals
// before erasing all scratch pages. No strings or device-specific IDs returned.
#include <libfdt.h>
#include "layout32.inc"

#define BIT32(x) (1ULL << (x))
static int value32(const void *tree, int node, const char *key, const char *value)
{
    int n;
    if (node < 0 || count(tree, node, key) != 1) return 0;
    const char *p = fdt_getprop(tree, node, key, &n);
    return p && n > 0 && (unsigned)n == strlen(value)+1 && !memcmp(p, value, n);
}

static int enabled32(const void *tree, int node)
{
    return value32(tree, node, "status", "okay") || value32(tree, node, "status", "ok");
}

static uint64_t hardware32(const void *tree)
{
    int host = fdt_path_offset(tree, "/soc/ufshc@1d84000");
    int phy = fdt_path_offset(tree, "/soc/ufsphy_mem@1d80000");
    int soc = fdt_path_offset(tree, "/soc");
    uint64_t mask = 0;
    if (host >= 0) mask |= 1;
    if (phy >= 0) mask |= 2;
    if (enabled32(tree, host)) mask |= 4;
    if (enabled32(tree, phy)) mask |= 8;
    if (value32(tree, host, "compatible", "qcom,ufshc")) mask |= 16;
    if (value32(tree, phy, "compatible", "qcom,ufs-phy-qmp-v4-cliffs")) mask |= 32;
    if (soc >= 0 && (!count(tree, soc, "status") || enabled32(tree, soc))) mask |= 64;
    if (host >= 0 && phy >= 0) {
        int n, m;
        const uint8_t *a = fdt_getprop(tree, host, "phys", &n);
        const uint8_t *b = fdt_getprop(tree, phy, "phandle", &m);
        if (a && b && n == 4 && m == 4 && !memcmp(a, b, 4) &&
            load_be(a, 4) > 0 && load_be(a, 4) < UINT32_MAX &&
            count(tree, host, "phys") == 1 && count(tree, phy, "phandle") == 1)
            mask |= 128;
        a = fdt_getprop(tree, phy, "#phy-cells", &n);
        if (a && n == 4 && !load_be(a, 4) && count(tree, phy, "#phy-cells") == 1)
            mask |= 256;
    }
    if (fdt_path_offset(tree, "/firmware/android") == -FDT_ERR_NOTFOUND) mask |= 512;
    int chosen = fdt_path_offset(tree, "/chosen");
    if (chosen >= 0 && count(tree, chosen, "bootargs") == 1) mask |= 1024;
    return mask;
}

// Compare the original node sequence to the packed copy. The only permitted
// changes are the two original pointers and one exact no-map leaf.
static int equal32(const void *a, const void *b)
{
    int chosen = fdt_path_offset(a, "/chosen");
    int extra = fdt_path_offset(b, "/reserved-memory/" GUARD);
    int i = -1, j = -1, u = -1, v = -1, skipped = 0, changed = 0;
    if (chosen < 0 || extra < 0 || fdt_first_subnode(b, extra) != -FDT_ERR_NOTFOUND) return 0;
    int off, fields = 0;
    fdt_for_each_property_offset(off, b, extra) ++fields;
    if (off != -FDT_ERR_NOTFOUND || fields != 2) return 0;
    for (;;) {
        i = fdt_next_node(a, i, &u);
        j = fdt_next_node(b, j, &v);
        if (j == extra) {
            ++skipped;
            j = fdt_next_node(b, j, &v);
        }
        if (i < 0 || j < 0 || u < 0 || v < 0)
            return i >= 0 && j >= 0 && u == -1 && v == -1 && skipped == 1 && changed == 3;
        int l, r;
        const char *aa = fdt_get_name(a, i, &l), *bb = fdt_get_name(b, j, &r);
        if (u != v || !aa || !bb || l != r || memcmp(aa, bb, l)) return 0;
        int x = fdt_first_property_offset(a, i), y = fdt_first_property_offset(b, j);
        while (x >= 0 && y >= 0) {
            const char *an, *bn;
            const void *ap = fdt_getprop_by_offset(a, x, &an, &l);
            const void *bp = fdt_getprop_by_offset(b, y, &bn, &r);
            if (!ap || !bp || !an || !bn || !same(an, bn) || l != r || l < 0) return 0;
            if (i == chosen && (same(an, "linux,initrd-start") || same(an, "linux,initrd-end"))) {
                unsigned delta = same(an, "linux,initrd-start") ? 0 : NBYTES;
                if ((l != 8 && l != 4) || load_be(ap, l) != SOURCE+delta ||
                    load_be(bp, l) != TARGET+delta) return 0;
                changed |= delta ? 2 : 1;
            } else if (memcmp(ap, bp, l)) return 0;
            x = fdt_next_property_offset(a, x);
            y = fdt_next_property_offset(b, y);
        }
        if (x != -FDT_ERR_NOTFOUND || y != -FDT_ERR_NOTFOUND) return 0;
    }
}

static uint64_t pointers32(const void *dt, int chosen)
{
    uint64_t facts = 0;
    if (chosen < 0) return 0;
    for (int i = 0; i < 2; ++i) {
        int n;
        const char *key = i ? "linux,initrd-end" : "linux,initrd-start";
        const uint8_t *p = fdt_getprop(dt, chosen, key, &n);
        if (!p || count(dt, chosen, key) != 1) continue;
        facts |= BIT32(8+i);
        if (n != 4 && n != 8) continue;
        facts |= (uint64_t)n << (4*i);
        if (load_be(p, n) == SOURCE+(i ? NBYTES : 0)) facts |= BIT32(10+i);
    }
    return facts;
}

void inspect32(const void *tree, unsigned n, void *copy, unsigned cap,
               unsigned long long facts[4])
{
    if (!tree || !copy || n < 40 || n > MAXTREE || cap != MAXTREE ||
        fdt_check_full(tree, n) || fdt_totalsize(tree) != n || fdt_version(tree) != 17) return;
    uint64_t mask = 1;
    int path = fdt_path_offset(tree, "/reserved-memory");
    int chosen = fdt_path_offset(tree, "/chosen");
    facts[2] = hardware32(tree);
    facts[3] = pointers32(tree, chosen);
    if (cells(tree, 0, "#address-cells")) mask |= BIT32(1);
    if (cells(tree, 0, "#size-cells")) mask |= BIT32(2);
    if (path >= 0) {
        mask |= BIT32(3);
        if (cells(tree, path, "#address-cells")) mask |= BIT32(4);
        if (cells(tree, path, "#size-cells")) mask |= BIT32(5);
        int len;
        if (fdt_getprop(tree, path, "ranges", &len) && !len) mask |= BIT32(6);
        if (count(tree, path, "status") == 0) mask |= BIT32(7);
        if (fdt_subnode_offset(tree, path, GUARD) == -FDT_ERR_NOTFOUND) mask |= BIT32(8);
    }
    if (!fdt_num_mem_rsv(tree)) mask |= BIT32(9);
    if (chosen >= 0) mask |= BIT32(10);
    int root = parent(tree);
    if (root >= 0) {
        mask |= BIT32(11);
        if (clear_layout(tree, root)) mask |= BIT32(12);
    }
    if (mask == 0x1fff && protect_pair(tree, copy, n, cap, SOURCE, NBYTES, TARGET)) {
        mask |= BIT32(13);
        facts[1] = fdt_totalsize(copy);
        if (equal32(tree, copy)) mask |= BIT32(14);
        if (hardware32(copy) == facts[2]) mask |= BIT32(15);
    }
    facts[0] = mask;
}
