// SPDX-License-Identifier: MIT
// Embedded Android GKI as a load/unload target only. Only a bitmask escapes.
#define Z_SIZE 14774505U
#define GKI_SIZE 35817984U
#define RD_PAGES EFI_SIZE_TO_PAGES(0x154d844U)
#define DT_PAGES EFI_SIZE_TO_PAGES(0x200000U)

__asm__(".section .rdata,\"dr\"\n.balign 16\ngki_z:\n.incbin \"GKI.z\"\n"
        "gki_end:\n.text");
extern UINT8 gki_z[], gki_end[];

static UINT32 Probe(EFI_BOOT_SERVICES *bs, EFI_DECOMPRESS_PROTOCOL *dec, EFI_HANDLE parent)
{
    EFI_HANDLE trial = NULL;
    EFI_STATUS status;
    EFI_PHYSICAL_ADDRESS rd = 0, dt = 0;
    VOID *buf = NULL, *scratch = NULL;
    UINT32 size, temp, crc, bits = 0;

    if ((UINTN)gki_end - (UINTN)gki_z != Z_SIZE ||
        EFI_ERROR(bs->CalculateCrc32(gki_z, Z_SIZE, &crc)) || crc != 0x87e176f0U)
        return 0;
    bits |= 1;
    if (EFI_ERROR(dec->GetInfo(dec, gki_z, Z_SIZE, &size, &temp)) ||
        size != GKI_SIZE || !temp || temp > 1024 * 1024)
        return bits;
    if (EFI_ERROR(bs->AllocatePool(EfiLoaderData, size, &buf))) return bits;
    if (EFI_ERROR(bs->AllocatePool(EfiLoaderData, temp, &scratch))) goto done;
    status = dec->Decompress(dec, gki_z, Z_SIZE, buf, size, scratch, temp);
    if (!EFI_ERROR(bs->FreePool(scratch))) bits |= 512;
    if (EFI_ERROR(status) || EFI_ERROR(bs->CalculateCrc32(buf, size, &crc)) ||
        crc != 0xd0e4493aU)
        goto done;
    bits |= 2;
    status = bs->LoadImage(FALSE, parent, NULL, buf, size, &trial);
    if (EFI_ERROR(status) || !trial) goto done;
    bits |= 4;
    if (EFI_ERROR(bs->AllocatePages(AllocateAnyPages, EfiLoaderData, RD_PAGES, &rd)))
        goto done;
    bits |= 8;
    if (!EFI_ERROR(bs->AllocatePages(AllocateAnyPages, EfiLoaderData, DT_PAGES, &dt))) {
        bits |= 16;
        if (!EFI_ERROR(bs->FreePages(dt, DT_PAGES))) bits |= 32;
    }
    if (!EFI_ERROR(bs->FreePages(rd, RD_PAGES))) bits |= 64;
done:
    // LoadImage may return a handle even on an error. Never start that handle.
    if (trial && !EFI_ERROR(bs->UnloadImage(trial))) bits |= 128;
    if (!EFI_ERROR(bs->FreePool(buf))) bits |= 256;
    return bits;
}
