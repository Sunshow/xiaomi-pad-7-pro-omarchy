/* SPDX-License-Identifier: GPL-2.0-only */
/* After the existing map length and stride checks. Separate counters from
 * the #M21 verification of the reserved window. Observe descriptors only. */
u64 muyu_stats[4];

static void mw_efi(const struct efi_boot_memmap *map)
{
    u64 conventional = 0, normal = 0, types = 0;
    u32 full = 0, touches = 0, count = 0;
    unsigned long off;

    if (map->desc_size < sizeof(efi_memory_desc_t) || !map->map_size ||
        map->map_size > map->buff_size || map->map_size % map->desc_size ||
        map->map_size / map->desc_size > 4096)
        return;
    for (off = 0; off < map->map_size; off += map->desc_size) {
        const efi_memory_desc_t *d = (const void *)map->map + off;
        u64 base = d->phys_addr, pages = d->num_pages;
        u32 hit;
        if (!pages || pages > ((U64_MAX - base) >> 12))
            return;
        hit = mw_intersect(base, base + (pages << 12), &full);
        for (u32 i = 0; i < 4; ++i)
            if (hit & (1U << i))
                types |= 1ULL << (i * 16 + (d->type < 15 ? d->type : 15));
        if ((d->attribute & EFI_MEMORY_WB) &&
            !(d->attribute & (EFI_MEMORY_RUNTIME | EFI_MEMORY_RP))) {
            if (pages > (U64_MAX >> 12) - normal)
                return;
            if (d->type == EFI_CONVENTIONAL_MEMORY)
                conventional += pages;
            if (d->type == EFI_CONVENTIONAL_MEMORY ||
                (d->type >= EFI_LOADER_CODE && d->type <= EFI_BOOT_SERVICES_DATA))
                normal += pages;
        }
        ++count;
        touches |= hit;
    }
    muyu_stats[0] = count | ((u64)touches << 16) | ((u64)full << 20);
    muyu_stats[1] = normal;
    muyu_stats[2] = conventional;
    muyu_stats[3] = types;
}
