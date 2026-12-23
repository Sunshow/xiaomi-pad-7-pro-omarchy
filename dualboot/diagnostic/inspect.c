// SPDX-License-Identifier: MIT
// Pre-relocation, read-only inspection for the 8 GiB muyu. No MMIO or storage.
#include <libfdt.h>
typedef uint8_t u8;
typedef uint32_t u32;
typedef uint64_t u64;

static bool ram(u64 a, u64 n) {
    if (!n || a > UINT64_MAX - n) return false;
    u64 e = a + n;
    // Intersect the observed #11 RAM with the fixed board exclusions. No probing.
    return (a >= 0xa1980000 && e <= 0xa6400000) ||
           (a >= 0xa7400000 && e <= 0xd3a00000) ||
           (a >= 0xe34b0000 && e <= 0xe3940000) ||
           (a >= 0xe6440000 && e <= 0xf9800000) ||
           (a >= 0x8c0000000 && e <= 0x9f7f40000);
}

static bool overlap(u64 a, u64 n, u64 b, u64 m) {
    if (!n || !m) return false;
    return a < b ? b-a < n : a-b < m;
}

static bool destination(u64 a, u64 n) {
    // Conservative: mailbox, FD, page tables, stack, heaps, and full FAT reserve.
    return overlap(a, n, 0xb0000000, 0x1c000000);
}

static u64 read_be(const u8 *p, int len) {
    u64 v = 0;
    if (p && (len == 4 || len == 8))
        for (int i = 0; i < len; ++i) v = (v << 8) | p[i];
    return v;
}

static u64 number(const void *tree, int node, const char *key) {
    int n;
    const u8 *p = fdt_getprop(tree, node, key, &n);
    return read_be(p, n);
}

// Only parse the exact, flat slot_suffix field. Never copy arbitrary bytes.
static u8 slot(const u8 *p, size_t n) {
    while (n && !p[n-1]) n--;
    if (n == 4 && p[0] == '"' && p[3] == '"') { p++; n -= 2; }
    if (n != 2 || p[0] != '_') return '!';
    return p[1] == 'a' ? 'A' : p[1] == 'b' ? 'B' : '!';
}

static u8 merge(u8 a, u8 b) {
    if (a == '-') return b;
    if (b == '-' || a == b) return a;
    return '!';
}

static bool ws(u8 c) { return c == ' ' || c == '\t'; }
static bool sep(u8 c) { return !c || ws(c) || c == '\r' || c == '\n'; }

static u8 scan(const u8 *p, size_t n) {
    const char key[] = "androidboot.slot_suffix";
    size_t k = sizeof(key)-1;
    u8 found = '-';
    for (size_t i = 0; i < n;) {
        while (i < n && sep(p[i])) ++i;
        if (i == n) break;
        if (k < n-i && !memcmp(p+i, key, k) && (ws(p[i+k]) || p[i+k] == '=')) {
            i += k;
            while (i < n && ws(p[i])) ++i;
            if (i == n || p[i++] != '=') return '!';
            while (i < n && ws(p[i])) ++i;
            size_t first = i;
            while (i < n && !sep(p[i])) ++i;
            found = merge(found, slot(p+first, i-first));
        } else {
            while (i < n && !sep(p[i])) ++i;
        }
    }
    return found;
}

static u32 le32(const u8 *p) {
    return p[0] | (u32)p[1]<<8 | (u32)p[2]<<16 | (u32)p[3]<<24;
}

// The kernel allows 0..3 extra padding bytes. Inspect only a checked trailer.
static u8 config(const u8 *end, u64 n) {
    for (u32 pad = 0; pad <= 3 && n >= pad + 20; ++pad) {
        const u8 *h = end - pad - 20;
        if (memcmp(h+8, "#BOOTCONFIG\n", 12)) continue;
        u32 len = le32(h);
        if (!len || len > 32767 || len > n-pad-20) return '!';
        const u8 *text = h-len;
        u32 sum = 0;
        for (u32 i = 0; i < len; ++i) sum += text[i];
        if (sum != le32(h+4)) return '!';
        u8 s = scan(text, len);
        return s == '-' ? '0' : s;
    }
    return '-';
}

static u8 reservations(const void *tree) {
    u8 flags = 0;
    int n = fdt_num_mem_rsv(tree);
    if (n < 0 || n > 1024) return 0x20;
    for (int i = 0; i < n; ++i) {
        u64 a, l;
        if (fdt_get_mem_rsv(tree, i, &a, &l) || l > UINT64_MAX-a) flags |= 0x20;
        else if (destination(a, l)) flags |= 0x10;
    }
    int r = fdt_path_offset(tree, "/reserved-memory");
    if (r < 0 || number(tree, r, "#address-cells") != 2 ||
        number(tree, r, "#size-cells") != 2) return flags | 0x20;
    int child, length;
    fdt_for_each_subnode(child, tree, r) {
        const u8 *p = fdt_getprop(tree, child, "reg", &length);
        if (!p) continue; // Dynamic allocations have no fixed location yet.
        if (length < 16 || length % 16) { flags |= 0x20; continue; }
        for (int i = 0; i < length; i += 16) {
            u64 a = read_be(p+i, 8), l = read_be(p+i+8, 8);
            if (l > UINT64_MAX-a) flags |= 0x20;
            else if (destination(a, l)) flags |= 0x10;
        }
    }
    return flags;
}

static void inspect(u64 f, u64 image, u64 size, u8 *r) {
    const void *tree = (const void *)f;
    if (!f) return;
    r[0] = 'R';
    if (f%8 || !ram(f, 40)) return;
    r[0] = 'H';
    if (fdt_magic(tree) != FDT_MAGIC || fdt_version(tree) != 17) return;
    u32 len = fdt_totalsize(tree);
    if (len < 40 || len > 2*1024*1024 || !ram(f, len)) return;
    if (destination(f, len)) r[6] |= 1;
    if (overlap(f, len, image, size)) { r[6] |= 4; return; }
    r[0] = 'F';
    if (fdt_check_full(tree, len)) return;
    r[0] = 'Y';
    r[6] |= reservations(tree);
    int n, node = fdt_path_offset(tree, "/firmware/android");
    if (node >= 0) {
        const u8 *p = fdt_getprop(tree, node, "slot_suffix", &n);
        if (p) r[2] = slot(p, n);
    }
    node = fdt_path_offset(tree, "/chosen");
    if (node < 0) { r[0] = 'C'; return; }
    const u8 *args = fdt_getprop(tree, node, "bootargs", &n);
    if (args) r[3] = n >= 0 && n <= 32768 ? scan(args, n) : '!';
    u64 a = number(tree, node, "linux,initrd-start");
    u64 e = number(tree, node, "linux,initrd-end");
    if (!a && !e) return;
    r[1] = 'R';
    if (!a || a >= e || e-a > 128*1024*1024 || !ram(a, e-a)) return;
    u64 bytes = e-a;
    r[7] = (u8)(bytes >> 20);
    if (destination(a, bytes)) r[6] |= 2;
    if (overlap(a, bytes, image, size)) r[6] |= 4;
    if (overlap(a, bytes, f, len)) r[6] |= 8;
    if (r[6] & 12) return;
    r[1] = 'Y';
    r[4] = config((const u8 *)e, bytes);
}

void diagnose(u64 f, u64 image, u64 size, u8 *disk) {
    u8 result[8] = { '-', '-', '-', '-', '-', '-', 0, 0 };
    inspect(f, image, size, result);
    u8 cfg = result[4] == '0' ? '-' : result[4];
    result[5] = merge(merge(result[2], result[3]), cfg);
    // Fixed, sector-aligned marker checked at pack time. Modify only our own RAM.
    for (u32 i = 0; i < 1024*1024; i += 512) {
        if (memcmp(disk+i, "MUYU05__PENDING!", 16)) continue;
        for (int j = 0; j < 8; ++j) disk[i+8+j] = result[j];
        return;
    }
}
