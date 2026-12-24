// SPDX-License-Identifier: MIT
// QEMU virt only. The Python harness supplies the audited file reader from
// probe.c and embeds only a synthetic initramfs and a QEMU virt DT.
#include <Protocol/DevicePath.h>
#include <Protocol/LoadFile2.h>
#include <Guid/Fdt.h>

__asm__(".section .rdata,\"dr\"\n.balign 16\nlab_rd:\n.incbin \"initrd\"\n"
        "lab_end:\n.balign 16\nlab_tree:\n.incbin \"virt.dtb\"\n.text");
extern UINT8 lab_rd[], lab_end[], lab_tree[];

static EFI_STATUS EFIAPI provide(EFI_LOAD_FILE2_PROTOCOL *self, EFI_DEVICE_PATH_PROTOCOL *path,
        BOOLEAN policy, UINTN *size, VOID *dest) {
    UINTN n = (UINTN)lab_end - (UINTN)lab_rd;
    if (!self || !path || !size || policy || path->Type != END_DEVICE_PATH_TYPE ||
        path->SubType != END_ENTIRE_DEVICE_PATH_SUBTYPE)
        return EFI_INVALID_PARAMETER;
    if (!dest || *size < n) {
        *size = n;
        return EFI_BUFFER_TOO_SMALL;
    }
    bs->CopyMem(dest, lab_rd, n);
    *size = n;
    note("vm: synthetic initrd supplied\r\n");
    return EFI_SUCCESS;
}

static EFI_LOAD_FILE2_PROTOCOL loader = {provide};
static struct {
    VENDOR_DEVICE_PATH vendor;
    EFI_DEVICE_PATH_PROTOCOL end;
} source = {
    {{MEDIA_DEVICE_PATH, MEDIA_VENDOR_DP, {sizeof(VENDOR_DEVICE_PATH), 0}},
     {0x5568e427, 0x68fc, 0x4f3d, {0xac, 0x74, 0xca, 0x55, 0x52, 0x31, 0xcc, 0x68}}},
    {END_DEVICE_PATH_TYPE, END_ENTIRE_DEVICE_PATH_SUBTYPE, {4, 0}}
};

EFI_STATUS EFIAPI Lab(EFI_HANDLE self, EFI_SYSTEM_TABLE *st) {
    static const CHAR16 vendor[] = L"Ubuntu distribution of EDK II";
    static CHAR16 args[] = L"console=ttyAMA0 earlycon=pl011,0x09000000 loglevel=7";
    EFI_GUID io = EFI_SERIAL_IO_PROTOCOL_GUID, dec = EFI_DECOMPRESS_PROTOCOL_GUID;
    EFI_GUID li = EFI_LOADED_IMAGE_PROTOCOL_GUID, fs = EFI_SIMPLE_FILE_SYSTEM_PROTOCOL_GUID;
    EFI_GUID dp = EFI_DEVICE_PATH_PROTOCOL_GUID, lf = EFI_LOAD_FILE2_PROTOCOL_GUID;
    EFI_GUID fdt = FDT_TABLE_GUID;
    EFI_LOADED_IMAGE_PROTOCOL *loaded;
    EFI_SIMPLE_FILE_SYSTEM_PROTOCOL *vol;
    EFI_FILE_PROTOCOL *root;
    EFI_HANDLE child = NULL, dev = NULL;
    EFI_STATUS rc;
    if (!st->FirmwareVendor) return EFI_UNSUPPORTED;
    for (UINTN i = 0; i < sizeof(vendor)/sizeof(*vendor); i++)
        if (st->FirmwareVendor[i] != vendor[i]) return EFI_UNSUPPORTED;
    bs = st->BootServices;
    if (EFI_ERROR(bs->LocateProtocol(&io, NULL, (VOID **)&serial))) return EFI_UNSUPPORTED;
    note("vm: begin GKI test\r\n");
    if (EFI_ERROR(bs->LocateProtocol(&dec, NULL, (VOID **)&codec)) ||
        EFI_ERROR(bs->HandleProtocol(self, &li, (VOID **)&loaded)) ||
        EFI_ERROR(bs->HandleProtocol(loaded->DeviceHandle, &fs, (VOID **)&vol)) ||
        EFI_ERROR(vol->OpenVolume(vol, &root))) return EFI_NOT_FOUND;
    rc = load(self, root, L"\\EFI\\muyu\\GKI.z", 14774505, 35817984,
              0x87e176f0, 0xd0e4493a, &child);
    root->Close(root);
    if (EFI_ERROR(rc)) return rc;
    if (EFI_ERROR(bs->HandleProtocol(child, &li, (VOID **)&loaded))) return EFI_NOT_FOUND;
    loaded->LoadOptions = args;
    loaded->LoadOptionsSize = sizeof(args);
    if (EFI_ERROR(bs->InstallConfigurationTable(&fdt, lab_tree))) return EFI_UNSUPPORTED;
    rc = bs->InstallMultipleProtocolInterfaces(&dev, &dp, &source, &lf, &loader, NULL);
    if (!EFI_ERROR(rc)) {
        note("vm: start GKI\r\n");
        bs->StartImage(child, NULL, NULL);
        note("vm: unexpected return\r\n");
    }
    // Never leave UEFI with pointers back into an unloaded application.
    for (;;) bs->Stall(1000000);
}
