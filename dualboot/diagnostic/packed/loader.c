// SPDX-License-Identifier: MIT
// One embedded Linux image. No files, runtime services or block I/O.
#include <Uefi.h>
#include <Protocol/Decompress.h>

#define RAW_SIZE 63443456U
#define RECORD 0x1d59040U
#define TAG 0x313259554d55594dULL

__asm__(".section .rdata,\"dr\"\n.balign 16\npacked:\n.incbin \"linux.z\"\n"
        "packed_end:\n.text");
extern UINT8 packed[], packed_end[];

// The entry writes only words 1..15 into the FAT copy before EFI starts.
static volatile UINT64 report[24] = {TAG};

EFI_STATUS EFIAPI Launch(EFI_HANDLE parent, EFI_SYSTEM_TABLE *st)
{
    EFI_BOOT_SERVICES *bs = st->BootServices;
    EFI_DECOMPRESS_PROTOCOL *decoder;
    EFI_GUID id = EFI_DECOMPRESS_PROTOCOL_GUID;
    EFI_HANDLE child = NULL;
    EFI_STATUS status;
    VOID *scratch = NULL;
    UINT8 *image = NULL;
    UINT64 *slot;
    UINT32 crc, size, temp;

    if ((UINTN)packed_end - (UINTN)packed != PACK_SIZE ||
        EFI_ERROR(bs->CalculateCrc32(packed, PACK_SIZE, &crc)) || crc != PACK_CRC)
        return EFI_CRC_ERROR;
    if (report[0] != TAG) return EFI_COMPROMISED_DATA;
    for (UINTN i = 16; i < 24; ++i)
        if (report[i]) return EFI_COMPROMISED_DATA;
    status = bs->LocateProtocol(&id, NULL, (VOID **)&decoder);
    if (EFI_ERROR(status)) return status;
    status = decoder->GetInfo(decoder, packed, PACK_SIZE, &size, &temp);
    if (EFI_ERROR(status)) return status;
    if (size != RAW_SIZE || !temp || temp > 1024 * 1024) return EFI_BAD_BUFFER_SIZE;
    status = bs->AllocatePool(EfiLoaderData, size, (VOID **)&image);
    if (EFI_ERROR(status)) return status;
    status = bs->AllocatePool(EfiLoaderData, temp, &scratch);
    if (EFI_ERROR(status)) goto done;
    status = decoder->Decompress(decoder, packed, PACK_SIZE, image, size, scratch, temp);
    bs->FreePool(scratch);
    if (EFI_ERROR(status)) goto done;
    status = EFI_CRC_ERROR;
    if (EFI_ERROR(bs->CalculateCrc32(image, size, &crc)) || crc != RAW_CRC) goto done;
    slot = (UINT64 *)(image + RECORD);
    status = EFI_COMPROMISED_DATA;
    if (slot[0] != TAG) goto done;
    for (UINTN i = 1; i < 24; ++i)
        if (slot[i]) goto done;
    for (UINTN i = 1; i < 16; ++i)
        slot[i] = report[i];
    status = bs->LoadImage(FALSE, parent, NULL, image, size, &child);
    if (EFI_ERROR(status) && child) bs->UnloadImage(child);
done:
    bs->FreePool(image);
    if (EFI_ERROR(status)) return status;
    return child ? bs->StartImage(child, NULL, NULL) : EFI_LOAD_ERROR;
}
