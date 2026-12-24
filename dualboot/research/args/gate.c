// SPDX-License-Identifier: MIT
// Only the two synthetic normal QEMU bootargs and one laboratory config.
// Refuse every other input, including an additional slot or boot mode.
#include <libfdt.h>
#define LAB_ARGS "console=ttyAMA0 earlycon=pl011,0x09000000 loglevel=7 muyu_dt=1"

static uint32_t le32(const uint8_t *p)
{
    return p[0] | (uint32_t)p[1] << 8 | (uint32_t)p[2] << 16 | (uint32_t)p[3] << 24;
}

int lab_inputs(const void *tree, size_t size, const uint8_t *rd, size_t length)
{
    const char plain[] = LAB_ARGS;
    const char force[] = LAB_ARGS " androidboot.force_normal_boot=1";
    const char body[] = "androidboot.hardware = \"muyu-lab\"\nandroidboot.slot_suffix = \"_a\"\n";
    int node, n, count = 0, off;
    const uint8_t *tail, *text;
    uint32_t sum = 0;

    if (!tree || size < 40 || size > 2097152 || fdt_check_full(tree, size) ||
        fdt_totalsize(tree) != size || fdt_path_offset(tree, "/firmware/android") != -FDT_ERR_NOTFOUND)
        return 0;
    node = fdt_path_offset(tree, "/chosen");
    if (node < 0) return 0;
    fdt_for_each_property_offset(off, tree, node) {
        const char *key = NULL;
        const char *p = fdt_getprop_by_offset(tree, off, &key, &n);
        if (!p || !key) return 0;
        if (strlen(key) == 8 && !memcmp(key, "bootargs", 8)) {
            ++count;
            if (!((n == (int)sizeof(plain) && !memcmp(p, plain, sizeof(plain))) ||
                  (n == (int)sizeof(force) && !memcmp(p, force, sizeof(force)))))
                return 0;
        }
    }
    if (off != -FDT_ERR_NOTFOUND || count != 1 || !rd || length != 440815) return 0;
    tail = rd + length - 20;
    if (le32(tail) != 865 || memcmp(tail + 8, "#BOOTCONFIG\n", 12)) return 0;
    text = tail - 865;
    if (memcmp(text, body, sizeof(body)-1)) return 0;
    for (size_t i = 0; i < 865; ++i) {
        if (i >= sizeof(body)-1 && text[i] != '\n') return 0;
        sum += text[i];
    }
    return sum == le32(tail+4);
}

// The freestanding COFF build also links the string-list and path helpers.
void *memmove(void *dst, const void *src, size_t n)
{
    uint8_t *d = dst;
    const uint8_t *s = src;
    if ((uintptr_t)d <= (uintptr_t)s) {
        for (size_t i = 0; i < n; ++i) d[i] = s[i];
    } else {
        while (n) { --n; d[n] = s[n]; }
    }
    return dst;
}

void *memcpy(void *dst, const void *src, size_t n)
{
    return memmove(dst, src, n);
}

size_t strnlen(const char *s, size_t n)
{
    size_t i = 0;
    while (i < n && s[i]) ++i;
    return i;
}
