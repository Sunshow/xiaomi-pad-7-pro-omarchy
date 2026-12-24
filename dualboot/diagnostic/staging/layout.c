// SPDX-License-Identifier: MIT
// Runs on the entry stub's own stack. Never copy a tree, initrd or property.
#include "inspect.c"
#define STAGE 0xc6000000ULL
#define SPACE 0x02000000ULL

static bool equal(const char *s, const char *word) {
    return s && strlen(s) == strlen(word) && !memcmp(s, word, strlen(word));
}

static bool in_range(u64 cell, u64 start, u64 len) {
    return cell >= start && cell - start < len;
}

// A count of candidate references, not a proof of reachability. Count 32-bit
// cells and a high-RAM address if it ends in this cell. Never follow pointers.
static bool hints(const void *t, int chosen, u64 *a) {
    int r = fdt_path_offset(t, "/reserved-memory");
    int off = -1, prop;
    unsigned budget = 131072;
    while ((off = fdt_next_node(t, off, NULL)) >= 0) {
        if (!budget--) return false;
        fdt_for_each_property_offset(prop, t, off) {
            const char *key = NULL;
            int n;
            const u8 *p = fdt_getprop_by_offset(t, prop, &key, &n);
            if (!budget-- || !p || !key || n < 0) return false;
            if (off == chosen && (equal(key, "linux,initrd-start") ||
                                  equal(key, "linux,initrd-end"))) continue;
            for (int i = 0; i+4 <= n; i+=4) {
                u64 v = read_be(p+i, 4);
                u64 wide = i ? read_be(p+i-4, 8) : v;
                a[9] += in_range(a[1] >> 32 ? wide : v, a[1], a[2]);
                a[10] += in_range(a[3] >> 32 ? wide : v, a[3], a[4]);
                a[11] += in_range(v, STAGE, SPACE);
            }
        }
        if (prop != -FDT_ERR_NOTFOUND) return false;
    }
    if (off != -FDT_ERR_NOTFOUND || r < 0) return false;
    fdt_for_each_subnode(off, t, r) {
        if (!budget--) return false;
        if (!fdt_getprop(t, off, "reg", NULL) && fdt_getprop(t, off, "size", NULL))
            a[7]++;
    }
    return off == -FDT_ERR_NOTFOUND;
}

void probe(u64 f, u64 image, u64 size, u64 *a) {
    const void *tree = (const void *)f;
    u8 r[8] = {'-', '-', '-', '-', '-', '-', 0, 0};
    for (int i = 0; i < 16; ++i) a[i] = 0;
    inspect(f, image, size, r);
    r[5] = merge(merge(r[2], r[3]), r[4] == '0' ? '-' : r[4]);
    for (int i = 0; i < 8; ++i) a[5] |= (u64)r[i] << (8*i);
    a[12] = size;
    a[13] = image;
    a[15] = 0x4d3230;
    if (overlap(image, size, STAGE, SPACE)) a[6] |= 1;
    if (r[0] != 'Y' || r[1] != 'Y') { a[6] |= 2; return; }
    int node = fdt_path_offset(tree, "/chosen");
    int len1 = 0, len2 = 0;
    if (node < 0) { a[6] |= 2; return; }
    a[1] = f;
    a[2] = fdt_totalsize(tree);
    a[3] = number(tree, node, "linux,initrd-start");
    a[4] = number(tree, node, "linux,initrd-end") - a[3];
    if (overlap(f, a[2], STAGE, SPACE)) a[6] |= 4;
    if (overlap(a[3], a[4], STAGE, SPACE)) a[6] |= 8;
    if (a[2] > (2U<<20) || a[4] > (30U<<20)) a[6] |= 16;
    fdt_getprop(tree, node, "linux,initrd-start", &len1);
    fdt_getprop(tree, node, "linux,initrd-end", &len2);
    if (len1 != len2 || len1 != 8) a[6] |= 32;
    if (r[2] != '-' || r[3] != '-' || r[4] != 'B' || r[5] != 'B') a[6] |= 64;
    int count = fdt_num_mem_rsv(tree);
    if (count >= 0) a[8] = count;
    if (count < 0 || !hints(tree, node, a)) a[6] |= 128;
}
