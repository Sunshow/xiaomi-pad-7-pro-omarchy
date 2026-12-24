// SPDX-License-Identifier: MIT
// Test child for Ubuntu EDK II in QEMU. Returns before ExitBootServices().
#include <Uefi.h>
#include <Protocol/LoadFile2.h>
#include <Protocol/DevicePath.h>
#include <Protocol/SerialIo.h>

EFI_STATUS EFIAPI Returning(EFI_HANDLE image, EFI_SYSTEM_TABLE *st) {
    EFI_GUID lf = EFI_LOAD_FILE2_PROTOCOL_GUID, io = EFI_SERIAL_IO_PROTOCOL_GUID;
    EFI_BOOT_SERVICES *bs = st->BootServices;
    EFI_LOAD_FILE2_PROTOCOL *loader;
    EFI_SERIAL_IO_PROTOCOL *serial;
    EFI_DEVICE_PATH_PROTOCOL end = {END_DEVICE_PATH_TYPE, END_ENTIRE_DEVICE_PATH_SUBTYPE, {4,0}};
    UINTN n = 0;
    VOID *buffer = NULL;
    (void)image;
    if (EFI_ERROR(bs->LocateProtocol(&io, NULL, (VOID **)&serial)) ||
        EFI_ERROR(bs->LocateProtocol(&lf, NULL, (VOID **)&loader)) ||
        loader->LoadFile(loader, &end, FALSE, &n, NULL) != EFI_BUFFER_TOO_SMALL ||
        n != 22337604 || EFI_ERROR(bs->AllocatePool(EfiLoaderData, n, &buffer)))
        return EFI_NOT_FOUND;
    EFI_STATUS rc = loader->LoadFile(loader, &end, FALSE, &n, buffer);
    bs->FreePool(buffer);
    if (EFI_ERROR(rc) || n != 22337604) return EFI_BAD_BUFFER_SIZE;
    CHAR8 message[] = "vm: child received synthetic ramdisk and returned\r\n";
    n = sizeof(message) - 1;
    serial->Write(serial, &n, message);
    return RETURN_CODE;
}
