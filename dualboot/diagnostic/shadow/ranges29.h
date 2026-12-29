/* SPDX-License-Identifier: GPL-2.0-only */
/* Bounds from the isolated native-entry experiment. No allocation or
 * dereference via a physical address read from the tree or EFI map. */
static const u64 mw_ranges[][2] = {
    { 0xb2000000ULL, 0xb42d0000ULL },
    { 0xb6000000ULL, 0xb8000000ULL },
    { 0xb8000000ULL, 0xb954e000ULL },
    { 0xba000000ULL, 0xba200000ULL },
};

static u32 mw_intersect(u64 base, u64 end, u32 *full)
{
    u32 touches = 0;
    for (u32 i = 0; i < 4; ++i) {
        if (base < mw_ranges[i][1] && end > mw_ranges[i][0])
            touches |= 1U << i;
        if (base <= mw_ranges[i][0] && end >= mw_ranges[i][1])
            *full |= 1U << i;
    }
    return touches;
}
