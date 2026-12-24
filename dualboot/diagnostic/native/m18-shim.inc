// SPDX-License-Identifier: MIT
// Only the private contiguous Image in the known RAM / 05 FAT is accessed.
// No source pointers come from the Android tree or from a report.
struct path_record {
    u64 image, observed;
    u32 count, first, last, mark;
};
_Static_assert(sizeof(struct path_record) == 32, "record size");

void *sample_path(u8 *disk, u64 phase) {
    if (phase > 1 || ((u64)disk & 15)) return NULL;
    u8 *image = disk + 0x26000;
    if (memcmp(image + 56, "ARM\x64", 4) ||
        memcmp(image + 0x1738e2d, "#M18 SMP ", 9) ||
        le32(image + 0x1d58008) != 0x4d17)
        return NULL;

    const volatile u32 *text = (const volatile u32 *)(image + 0x3f8000);
    const volatile u64 *table = (const volatile u64 *)(image + 0x1d5a0f8);
    struct path_record *dest = (struct path_record *)(image + 0x1d58160) + phase;
    if (dest->mark) return NULL;
    struct path_record result = { .image = (u64)image, .mark = 0x4d180000 + phase };
    for (u32 i = 0; i < 1024; ++i) {
        u64 sum = 0;
        for (u32 j = 0; j < 16; ++j) sum = sum * 65599 + *text++;
        if (sum == table[i]) continue;
        if (!result.count) {
            result.first = i;
            result.observed = sum;
        }
        result.last = i;
        ++result.count;
    }
    *dest = result;
    return dest;
}
