// SPDX-License-Identifier: MIT
// #M31. Only inert EFI data pages. Never execute, register, retarget
// or publish a candidate. Always reclaim our pages before loading Linux.
#define VM31_BUF 14774505U
#define VM31_RAW 35817984U
#define VM31_RD  0x154d844U
#define VM31_DT  0xef5cbU
#define VM31_BASE 0xb6000000ULL
#define VM31_END  0xb8000000ULL
#define VM31_ORIG_DT 0xb68b0000ULL
#define VM31_ORIG_RD 0xb6ab1000ULL

__asm__(".section .rdata,\"dr\"\n.balign 16\nsample31:\n.incbin \"GKI.z\"\n"
        "end31:\n.text");
extern const UINT8 sample31[], end31[];
static _Alignas(16) UINT8 map31[32768];

static BOOLEAN reserved31(EFI_BOOT_SERVICES *bs) {
    UINTN key, step, n = sizeof(map31), count = 0;
    UINT32 revision;
    if (bs->GetMemoryMap(&n, (VOID *)map31, &key, &step, &revision) != EFI_SUCCESS ||
        !n || n > sizeof(map31) || step < sizeof(EFI_MEMORY_DESCRIPTOR) ||
        step % 8 || n % step)
        return FALSE;
    for (UINTN off = 0; off < n; off += step) {
        const EFI_MEMORY_DESCRIPTOR *d = (const VOID *)(map31+off);
        UINT64 base = d->PhysicalStart, pages = d->NumberOfPages;
        if (!pages || (base & 4095) || pages > ((~0ULL - base) >> 12))
            return FALSE;
        if (base >= VM31_END || base + (pages << 12) <= VM31_BASE)
            continue;
        if (base != VM31_BASE || pages != 8192 || d->Type != EfiReservedMemoryType ||
            (d->Attribute & (EFI_MEMORY_RP | EFI_MEMORY_RUNTIME)))
            return FALSE;
        ++count;
    }
    return count == 1;
}

static BOOLEAN crc31(EFI_BOOT_SERVICES *bs, const VOID *buf, UINTN n, UINT32 want) {
    UINT32 value;
    return bs->CalculateCrc32((VOID *)buf, n, &value) == EFI_SUCCESS && value == want;
}

static BOOLEAN zero31(VOID *where, UINTN size) {
    volatile UINT64 *p = where;
    UINT64 any = 0;
    for (UINTN i = 0; i < size / 8; ++i) any |= p[i];
    return !any;
}

static UINT64 trial31(EFI_BOOT_SERVICES *bs, EFI_DECOMPRESS_PROTOCOL *codec) {
    const UINT64 loc[] = {0xb2000000ULL, VM31_END, 0xba000000ULL};
    const UINTN pages[] = {0x22d0, EFI_SIZE_TO_PAGES(VM31_RD), 512};
    const UINT32 cdt = (UINT32)report[14], crd = (UINT32)(report[14] >> 32);
    UINT64 state = 1;
    BOOLEAN have[3] = {FALSE, FALSE, FALSE};
    UINT32 size, temp;
    VOID *scratch = NULL;
    _Static_assert(VM31_ORIG_DT + VM31_DT <= VM31_ORIG_RD &&
                   VM31_ORIG_RD + VM31_RD <= VM31_END &&
                   0xb2000000ULL + 0x22d0000 <= VM31_BASE &&
                   VM31_END + EFI_SIZE_TO_PAGES(VM31_RD)*4096 <= 0xba000000ULL &&
                   VM31_RAW <= 0x22d0000 && VM31_DT <= 0x200000, "layout");

    if (report[1] != VM31_ORIG_DT || report[2] != VM31_DT ||
        report[3] != VM31_ORIG_RD || report[4] != VM31_RD ||
        report[5] != 0x150342422d2d5959ULL || report[6] ||
        report[15] != 0x4d3231)
        return state;
    state |= 2;
    if (!reserved31(bs)) return state;
    state |= 4;
    if (crc31(bs, (VOID *)VM31_ORIG_DT, VM31_DT, cdt)) state |= 8;
    if (crc31(bs, (VOID *)VM31_ORIG_RD, VM31_RD, crd)) state |= 16;
    if (state != 31) return state;
    if ((UINTN)end31 - (UINTN)sample31 != VM31_BUF ||
        !crc31(bs, sample31, VM31_BUF, 0x87e176f0U) ||
        codec->GetInfo(codec, (VOID *)sample31, VM31_BUF, &size, &temp) != EFI_SUCCESS ||
        size != VM31_RAW || !temp || temp > 1024 * 1024)
        return state;
    state |= 32;
    for (UINTN i = 0; i < 3; ++i) {
        EFI_PHYSICAL_ADDRESS address = loc[i];
        EFI_STATUS rc = bs->AllocatePages(AllocateAddress, EfiLoaderData, pages[i], &address);
        if (rc != EFI_SUCCESS) {
            state |= (UINT64)(rc & 255) << (32 + 8*i);
            continue;
        }
        if (address != loc[i]) {
            state |= 1ULL << 56;
            if (bs->FreePages(address, pages[i]) != EFI_SUCCESS) state |= 1ULL << 57;
            continue;
        }
        state |= 1ULL << (6+i);
        have[i] = TRUE;
    }
    if (have[0] && have[1] && have[2] && reserved31(bs)) {
        state |= 1ULL << 9;
        if (bs->AllocatePool(EfiLoaderData, temp, &scratch) == EFI_SUCCESS) {
            state |= 1ULL << 10;
            bs->SetMem((VOID *)loc[0], pages[0]*4096, 0);
            if (codec->Decompress(codec, (VOID *)sample31, VM31_BUF, (VOID *)loc[0],
                                  size, scratch, temp) == EFI_SUCCESS &&
                crc31(bs, (VOID *)loc[0], size, 0xd0e4493aU) &&
                zero31((VOID *)(loc[0]+size), pages[0]*4096-size))
                state |= 1ULL << 11;
            bs->SetMem(scratch, temp, 0);
            if (bs->FreePool(scratch) == EFI_SUCCESS) state |= 1ULL << 12;
        }
        bs->CopyMem((VOID *)loc[1], (VOID *)VM31_ORIG_RD, VM31_RD);
        bs->CopyMem((VOID *)loc[2], (VOID *)VM31_ORIG_DT, VM31_DT);
        if (crc31(bs, (VOID *)loc[1], VM31_RD, crd)) state |= 1ULL << 13;
        if (crc31(bs, (VOID *)loc[2], VM31_DT, cdt)) state |= 1ULL << 14;
        if (crc31(bs, (VOID *)VM31_ORIG_DT, VM31_DT, cdt) &&
            crc31(bs, (VOID *)VM31_ORIG_RD, VM31_RD, crd)) state |= 1ULL << 15;
    }
    for (UINTN j = 3; j; --j) {
        UINTN i = j - 1;
        if (!have[i]) continue;
        bs->SetMem((VOID *)loc[i], pages[i]*4096, 0);
        if (zero31((VOID *)loc[i], pages[i]*4096)) state |= 1ULL << (16+i);
        if (bs->FreePages(loc[i], pages[i]) == EFI_SUCCESS) state |= 1ULL << (19+i);
    }
    if (reserved31(bs)) state |= 1ULL << 22;
    return state;
}
