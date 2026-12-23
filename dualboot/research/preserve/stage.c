// SPDX-License-Identifier: MIT
// QEMU fixture only. No boot header, EFI integration, board or storage access.
// The test reserves 32 MiB that RAM / 05 firmware still regards as DXE heap.
// Reuse the RAM / 05 preflight and trailer reader without changing the shim.
#include "inspect.c"

#define MiB (1024UL * 1024)
#define TREE 0xc6000000UL
#define DISK (TREE + 2 * MiB)
#define LIMIT (TREE + 32 * MiB)

static bool inside(u64 start, u64 n) {
    return start >= 0xac000000 && start < 0xcc000000 && n <= 0xcc000000 - start;
}

static void copy_bytes(u8 *to, const u8 *from, u64 n) {
    for (u64 i = 0; i < n; ++i) to[i] = from[i];
}

static void store_be(u8 *to, u64 address) {
    for (int i = 7; i >= 0; --i, address >>= 8) to[i] = (u8)address;
}

// Called before the original RAM / 05 stub. A zero return stops the VM fixture.
u64 stage(u64 addr) {
    const u8 *f = (const u8 *)addr;
    if ((addr & 7) || !inside(addr, 40) || fdt_magic(f) != FDT_MAGIC) return 0;
    u32 n = fdt_totalsize(f);
    if (n < 40 || n > DISK - TREE || !inside(addr, n) ||
        overlap(addr, n, TREE, LIMIT - TREE) || fdt_check_full(f, n)) return 0;

    int len, chosen = fdt_path_offset(f, "/chosen");
    const char tag[] = "muyu-lab,synthetic";
    const void *name = fdt_getprop(f, 0, "compatible", &len);
    if (chosen < 0 || !name || len != sizeof(tag) || memcmp(name, tag, sizeof(tag))) return 0;
    // Do not try to rebase unknown reservations or other firmware pointers.
    int reserved = fdt_path_offset(f, "/reserved-memory");
    if (fdt_num_mem_rsv(f) != 0 || reserved < 0 ||
        fdt_first_subnode(f, reserved) != -FDT_ERR_NOTFOUND) return 0;

    const u8 *lo = fdt_getprop(f, chosen, "linux,initrd-start", &len);
    if (!lo || len != 8) return 0;
    const u8 *hi = fdt_getprop(f, chosen, "linux,initrd-end", &len);
    if (!hi || len != 8) return 0;
    u64 a = read_be(lo, 8), e = read_be(hi, 8);
    if (a >= e || e-a > LIMIT-DISK || !inside(a, e-a) ||
        overlap(a, e-a, TREE, LIMIT-TREE) || overlap(a, e-a, addr, n)) return 0;

    u8 report[8] = {'-', '-', '-', '-', '-', '-', 0, 0};
    inspect(addr, 0xa8000000, 64 * MiB, report);
    // The synthetic fixture mirrors the observed bootconfig-only B suffix.
    if (memcmp(report, "YY--B", 5) || (report[6] & ~3)) return 0;

    u8 *dst = (u8 *)TREE;
    copy_bytes(dst, f, n);
    copy_bytes((u8 *)DISK, (const u8 *)a, e-a);
    store_be(dst + (lo-f), DISK);
    store_be(dst + (hi-f), DISK + (e-a));
    if (fdt_check_full(dst, n) ||
        number(dst, chosen, "linux,initrd-start") != DISK ||
        number(dst, chosen, "linux,initrd-end") != DISK + (e-a)) return 0;
    return TREE;
}
