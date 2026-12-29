// SPDX-License-Identifier: MIT
// Summarize the live EFI map, using the same map buffer as reserved31.
// This does not claim, read, write, or remap the framebuffer.
static UINT64 efi_view35(EFI_BOOT_SERVICES *bs, UINT64 *attrs)
{
    UINTN key, step, n=sizeof(map31);
    UINT32 revision;
    if (bs->GetMemoryMap(&n, (VOID *)map31, &key, &step, &revision)!=EFI_SUCCESS ||
        !n || n>sizeof(map31) || step<sizeof(EFI_MEMORY_DESCRIPTOR) || step%8 || n%step)
        return 0;
    const UINT64 start=0xe3940000ULL, end=0xe6440000ULL;
    UINT64 types=0, result=1, hits=0, pages=0;
    for (UINTN off=0;off<n;off+=step) {
        const EFI_MEMORY_DESCRIPTOR *d=(const VOID *)(map31+off);
        UINT64 a=d->PhysicalStart, len=d->NumberOfPages;
        if (!len || a%4096 || len>((~0ULL-a)>>12)) return 0;
        UINT64 b=a+(len<<12);
        if (b<=start || a>=end) continue;
        if (++hits>255) return 0;
        *attrs |= d->Attribute;
        types|=1ULL<<(d->Type<31?d->Type:31);
        if (a==start && b==end) result|=2;
        if (a<=0xe4200000ULL && b>=0xe4a00000ULL) result|=4;
        if (d->Attribute & (EFI_MEMORY_RUNTIME|EFI_MEMORY_RP|EFI_MEMORY_WP|EFI_MEMORY_RO)) result|=8;
        if (d->Attribute & EFI_MEMORY_WT) result|=16;
        if (d->Attribute & EFI_MEMORY_WB) result|=32;
        pages+=((b>end?end:b)-(a<start?start:a))>>12;
    }
    if (pages>65535) return 0;
    return result|(hits<<8)|(pages<<16)|(types<<32);
}
