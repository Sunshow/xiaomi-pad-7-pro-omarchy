// SPDX-License-Identifier: MIT
// Only used by the isolated virtual tests. This routine never dereferences
// the supplied physical numbers. Both regions must be claimed by the caller.
#include <libfdt.h>
int detach_pair(const void *, void *, unsigned, unsigned, unsigned long long, unsigned);

static int change(void *dt, int chosen, const char *key, uint64_t val)
{
    int width;
    if (!fdt_getprop(dt, chosen, key, &width)) return 0;
    if (width == 8) return !fdt_setprop_inplace_u64(dt, chosen, key, val);
    return width == 4 && val <= UINT32_MAX && !fdt_setprop_inplace_u32(dt, chosen, key, (uint32_t)val);
}

static int check_value(const void *dt, int chosen, const char *key, uint64_t val,
                       unsigned *offset, unsigned *width)
{
    int size;
    const uint8_t *bytes = fdt_getprop(dt, chosen, key, &size);
    if (!bytes || (size != 4 && size != 8)) return 0;
    uint64_t got = 0;
    for (int i = 0; i < size; ++i) got = got * 256 + bytes[i];
    *offset = bytes - (const uint8_t *)dt;
    *width = (unsigned)size;
    return got == val;
}

int retarget_pair(const void *src, void *dst, unsigned n, unsigned cap,
                  unsigned long long known, unsigned len, unsigned long long dest)
{
    // Validate the old pair, including duplicate properties, against the
    // separately checked original ramdisk. The NOP scratch is never published.
    if (!dest || (dest & 4095) || dest > UINT64_MAX - len ||
        (dest < known ? known-dest : dest-known) < len ||
        !detach_pair(src, dst, n, cap, known, len)) return 0;
    const uint8_t *before = src;
    uint8_t *after = dst;
    for (unsigned i = 0; i < n; ++i) after[i] = before[i];
    const char *lo = "linux,initrd-start", *hi = "linux,initrd-end";
    int chosen = fdt_path_offset(dst, "/chosen");
    unsigned x, y, nx, ny;
    if (chosen < 0 || !change(dst, chosen, lo, dest) || !change(dst, chosen, hi, dest+len) ||
        fdt_check_full(dst, n) || !check_value(dst, chosen, lo, dest, &x, &nx) ||
        !check_value(dst, chosen, hi, dest+len, &y, &ny) || nx != ny) return 0;
    for (unsigned i = 0; i < n; ++i)
        if ((i < x || i >= x+nx) && (i < y || i >= y+ny) && before[i] != after[i]) return 0;
    return 1;
}
