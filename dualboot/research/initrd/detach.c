// SPDX-License-Identifier: MIT
// Host/QEMU only. Receive the physical bounds separately from the DT.
// Never dereference those numbers. Caller supplies two independent buffers.
#include <libfdt.h>

static int unique_chosen(const void *tree)
{
    int node, selected = -1;
    fdt_for_each_subnode(node, tree, 0) {
        int n;
        const char *name = fdt_get_name(tree, node, &n);
        if (!name) return -1;
        if (n < 6 || memcmp(name, "chosen", 6)) continue;
        if (n > 6 && name[6] != '@') continue;
        if (selected >= 0 || n != 6) return -1;
        selected = node;
    }
    return node == -FDT_ERR_NOTFOUND ? selected : -1;
}

static int bounds(const void *tree, int node, const char *key, uint64_t expected, int *size)
{
    const uint8_t *bytes = fdt_getprop(tree, node, key, size);
    if (!bytes || (*size != 4 && *size != 8)) return 0;
    uint64_t value = 0;
    for (int i = 0; i < *size; ++i) value = (value << 8) | bytes[i];
    return value == expected;
}

int detach_pair(const void *src, void *dst, unsigned n, unsigned cap,
                unsigned long long known, unsigned len)
{
    uintptr_t a = (uintptr_t)src, b = (uintptr_t)dst;
    if (!a || !b || ((a | b) & 7) || n < 40 || n > (2u << 20) || cap < n ||
        a > UINTPTR_MAX - n || b > UINTPTR_MAX - n || (a < b ? b-a : a-b) < n ||
        !known || !len || known > UINT64_MAX - len || fdt_check_full(src, n) ||
        fdt_totalsize(src) != n || fdt_version(src) != 17) return 0;
    int start, end, node = unique_chosen(src);
    const char *lo = "linux,initrd-start", *hi = "linux,initrd-end";
    if (node < 0 || !bounds(src, node, lo, known, &start) ||
        !bounds(src, node, hi, known + len, &end) || start != end) return 0;
    for (unsigned i = 0; i < n; ++i)
        ((uint8_t *)dst)[i] = ((const uint8_t *)src)[i];
    // Overwrite the two property records in the copy with FDT_NOP words.
    // Keep the structure's size, offsets, strings and reserve map unchanged.
    if (fdt_nop_property(dst, node, lo) || fdt_nop_property(dst, node, hi) ||
        fdt_check_full(dst, n) || unique_chosen(dst) != node ||
        fdt_getprop(dst, node, lo, &start) || start != -FDT_ERR_NOTFOUND ||
        fdt_getprop(dst, node, hi, &end) || end != -FDT_ERR_NOTFOUND) return 0;
    return 1;
}
