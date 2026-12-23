// SPDX-License-Identifier: MIT
// ARM64 QEMU experiment only. The Android kernel is NEVER started.
// The host checks each test vector against a fixed SHA-256 digest.
#include <Uefi.h>
#include <Protocol/Decompress.h>
#include <Protocol/LoadedImage.h>
#include <Protocol/SerialIo.h>
#include <Protocol/SimpleFileSystem.h>

static EFI_BOOT_SERVICES *bs;
static EFI_SERIAL_IO_PROTOCOL *serial;
static EFI_DECOMPRESS_PROTOCOL *codec;

static void note(const char *s) {
    UINTN n = 0;
    while (s[n]) n++;
    serial->Write(serial, &n, (VOID *)s);
}

static EFI_STATUS load(EFI_HANDLE parent, EFI_FILE_PROTOCOL *root, CHAR16 *name,
                       UINT32 packed, UINT32 size, UINT32 before, UINT32 after,
                       EFI_HANDLE *image) {
    EFI_FILE_PROTOCOL *f;
    VOID *input = NULL, *data = NULL, *scratch = NULL;
    UINT32 crc, out, work;
    UINTN n = packed + 1; // Also reject trailing bytes.
    EFI_STATUS status = root->Open(root, &f, name, EFI_FILE_MODE_READ, 0);
    if (EFI_ERROR(status)) return status;
    status = bs->AllocatePool(EfiLoaderData, n, &input);
    if (!EFI_ERROR(status)) status = f->Read(f, &n, input);
    f->Close(f);
    if (EFI_ERROR(status)) goto done;
    if (n != packed || EFI_ERROR(bs->CalculateCrc32(input, n, &crc)) || crc != before) {
        note("lab: packed data rejected\r\n");
        status = EFI_COMPROMISED_DATA;
        goto done;
    }
    status = codec->GetInfo(codec, input, packed, &out, &work);
    if (EFI_ERROR(status)) goto done;
    if (out != size || !work || work > 1024 * 1024) {
        status = EFI_BAD_BUFFER_SIZE;
        goto done;
    }
    status = bs->AllocatePool(EfiLoaderData, work, &scratch);
    if (EFI_ERROR(status)) goto done;
    status = bs->AllocatePool(EfiLoaderData, size, &data);
    if (EFI_ERROR(status)) goto done;
    status = codec->Decompress(codec, input, packed, data, size, scratch, work);
    if (EFI_ERROR(status)) goto done;
    status = bs->CalculateCrc32(data, size, &crc);
    if (EFI_ERROR(status)) goto done;
    if (crc != after) {
        status = EFI_CRC_ERROR;
        goto done;
    }
    note("lab: decompressed and CRC checked\r\n");
    status = bs->LoadImage(FALSE, parent, NULL, data, size, image);
    if (EFI_ERROR(status) && *image) {
        bs->UnloadImage(*image);
        *image = NULL;
    }
done:
    if (data) bs->FreePool(data);
    if (scratch) bs->FreePool(scratch);
    if (input) bs->FreePool(input);
    return status;
}

EFI_STATUS EFIAPI Probe(EFI_HANDLE self, EFI_SYSTEM_TABLE *st) {
    EFI_GUID io = EFI_SERIAL_IO_PROTOCOL_GUID, dec = EFI_DECOMPRESS_PROTOCOL_GUID;
    EFI_GUID li = EFI_LOADED_IMAGE_PROTOCOL_GUID, fs = EFI_SIMPLE_FILE_SYSTEM_PROTOCOL_GUID;
    EFI_LOADED_IMAGE_PROTOCOL *loaded;
    EFI_SIMPLE_FILE_SYSTEM_PROTOCOL *vol;
    EFI_FILE_PROTOCOL *root;
    EFI_HANDLE gki = NULL, linux_image = NULL;
    bs = st->BootServices;
    if (EFI_ERROR(bs->LocateProtocol(&io, NULL, (VOID **)&serial))) return EFI_UNSUPPORTED;
    note("lab: started\r\n");
    if (EFI_ERROR(bs->LocateProtocol(&dec, NULL, (VOID **)&codec)) ||
        EFI_ERROR(bs->HandleProtocol(self, &li, (VOID **)&loaded)) ||
        EFI_ERROR(bs->HandleProtocol(loaded->DeviceHandle, &fs, (VOID **)&vol)) ||
        EFI_ERROR(vol->OpenVolume(vol, &root))) return EFI_NOT_FOUND;

    EFI_STATUS status = load(self, root, L"\\EFI\\muyu\\GKI.z", 14774505, 35817984,
                             0x87e176f0, 0xd0e4493a, &gki);
    if (EFI_ERROR(status)) {
        note("lab: GKI unavailable\r\n");
    } else {
        status = bs->UnloadImage(gki);
        if (EFI_ERROR(status)) {
            root->Close(root);
            return status;
        }
        note("lab: GKI loaded and unloaded\r\n");
    }
    status = load(self, root, L"\\EFI\\muyu\\Linux.z", 40268675, 63443456,
                  0x8c7ff016, 0xc54146ee, &linux_image);
    root->Close(root);
    if (EFI_ERROR(status)) return status;
    note("lab: starting Omarchy only\r\n");
    return bs->StartImage(linux_image, NULL, NULL);
}
