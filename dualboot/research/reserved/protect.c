// SPDX-License-Identifier: MIT
// Isolated VM model only. Never map the numeric addresses on the host.
// src and dst are independently owned. A failed copy is not publishable.
#include <libfdt.h>

int retarget_pair(const void *, void *, unsigned, unsigned,
                  unsigned long long, unsigned, unsigned long long);

#define GUARD "original@b6000000"
#define SOURCE 0xb6ab1000ULL
#define NBYTES 22337604U
#define TARGET 0xb8000000ULL
#define MAXTREE 0x200000U

static int same(const char *name, const char *key)
{
    size_t n = strlen(key);
    return strlen(name) == n && !memcmp(name, key, n);
}

static int count(const void *dt, int node, const char *key)
{
    int off, found = 0;
    fdt_for_each_property_offset(off, dt, node) {
        const char *name;
        int n;
        if (!fdt_getprop_by_offset(dt, off, &name, &n) || !name) return -1;
        if (same(name, key)) ++found;
    }
    return off == -FDT_ERR_NOTFOUND ? found : -1;
}

static int cells(const void *dt, int node, const char *key)
{
    int n;
    const fdt32_t *cell = fdt_getprop(dt, node, key, &n);
    return count(dt, node, key) == 1 && cell && n == 4 && fdt32_ld(cell) == 2;
}

static int parent(const void *dt)
{
    int node, found = -1;
    fdt_for_each_subnode(node, dt, 0) {
        int n;
        const char *name = fdt_get_name(dt, node, &n);
        if (!name) return -1;
        if (n < 15 || memcmp(name, "reserved-memory", 15)) continue;
        if (n > 15 && name[15] != '@') continue;
        if (n != 15 || found >= 0) return -1;
        found = node;
    }
    int n;
    if (node != -FDT_ERR_NOTFOUND || found < 0 || fdt_num_mem_rsv(dt) != 0 ||
        count(dt, found, "status") != 0 || count(dt, found, "ranges") != 1 ||
        !fdt_getprop(dt, found, "ranges", &n) || n ||
        !cells(dt, 0, "#address-cells") || !cells(dt, 0, "#size-cells") ||
        !cells(dt, found, "#address-cells") || !cells(dt, found, "#size-cells"))
        return -1;
    return found;
}

static uint64_t load_be(const uint8_t *p, int n)
{
    uint64_t value = 0;
    for (int i = 0; i < n; ++i) value = (value << 8) | p[i];
    return value;
}

static int disjoint(uint64_t base, uint64_t size)
{
    // Stock demura placeholders are pairs of zeros.
    if (!size) return base == 0;
    if (base > UINT64_MAX - size) return 0;
    const uint64_t spans[][2] = {
        {0xb2000000, 0xb42d0000}, {0xb6000000, 0xb8000000},
        {0xb8000000, 0xb954e000}, {0xba000000, 0xba200000}
    };
    for (unsigned i = 0; i < sizeof(spans)/sizeof(spans[0]); ++i)
        if (base < spans[i][1] && base + size > spans[i][0]) return 0;
    return 1;
}

static int clear_layout(const void *dt, int root)
{
    int node, dynamic = 0;
    fdt_for_each_subnode(node, dt, root) {
        int n, regs = count(dt, node, "reg"), sizes = count(dt, node, "size");
        const char *name = fdt_get_name(dt, node, &n);
        if (!name || same(name, GUARD) || fdt_first_subnode(dt, node) != -FDT_ERR_NOTFOUND)
            return 0;
        if (!regs && sizes == 1) {
            const uint8_t *size = fdt_getprop(dt, node, "size", &n);
            if (!size || n != 8 || !load_be(size, 8)) return 0;
            ++dynamic;
            continue;
        }
        if (regs != 1 || sizes != 0) return 0;
        const uint8_t *p = fdt_getprop(dt, node, "reg", &n);
        if (!p || n <= 0 || n % 16) return 0;
        for (int i = 0; i < n; i += 16)
            if (!disjoint(load_be(p+i, 8), load_be(p+i+8, 8))) return 0;
    }
    return node == -FDT_ERR_NOTFOUND && dynamic == 12;
}

static int verify(const void *dt, unsigned cap, const fdt32_t *reg)
{
    unsigned size = fdt_totalsize(dt);
    if (size > cap || fdt_check_full(dt, size)) return 0;
    int root = parent(dt), chosen = fdt_path_offset(dt, "/chosen");
    if (root < 0 || chosen < 0) return 0;
    int node = fdt_subnode_offset(dt, root, GUARD), n, lo, hi;
    if (node < 0 || count(dt, node, "reg") != 1 || count(dt, node, "no-map") != 1 ||
        !fdt_getprop(dt, node, "no-map", &n) || n) return 0;
    const void *actual = fdt_getprop(dt, node, "reg", &n);
    const uint8_t *start = fdt_getprop(dt, chosen, "linux,initrd-start", &lo);
    const uint8_t *end = fdt_getprop(dt, chosen, "linux,initrd-end", &hi);
    return actual && n == 16 && !memcmp(actual, reg, 16) && start && end &&
        (lo == 4 || lo == 8) && lo == hi && load_be(start, lo) == TARGET &&
        load_be(end, hi) == TARGET+NBYTES;
}

int protect_pair(const void *src, void *dst, unsigned n, unsigned cap,
                 unsigned long long known, unsigned len, unsigned long long dest)
{
    uintptr_t a = (uintptr_t)src, b = (uintptr_t)dst;
    if (known != SOURCE || len != NBYTES || dest != TARGET || cap > MAXTREE ||
        cap < n || cap-n < 128 || b > UINTPTR_MAX-cap || (b < a && a-b < cap) ||
        !retarget_pair(src, dst, n, cap, known, len, dest)) return 0;
    int root = parent(dst);
    if (root < 0 || !clear_layout(dst, root) || fdt_open_into(dst, dst, (int)cap))
        return 0;
    root = parent(dst);
    if (root < 0) return 0;
    int node = fdt_add_subnode(dst, root, GUARD);
    const fdt32_t reg[4] = {0, cpu_to_fdt32(0xb6000000), 0, cpu_to_fdt32(0x2000000)};
    if (node < 0 || fdt_setprop(dst, node, "reg", reg, sizeof(reg)) ||
        fdt_setprop(dst, node, "no-map", "", 0) || fdt_pack(dst)) return 0;
    return verify(dst, cap, reg);
}
