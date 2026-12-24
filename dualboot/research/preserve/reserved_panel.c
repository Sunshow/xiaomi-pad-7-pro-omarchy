// SPDX-License-Identifier: MIT
// Generic QEMU virt only. Compile with the RAM / 04 menu in a separate
// test directory. The device firmware and the trial image stay unchanged.
#define Panel OriginalPanel
#include "virtual_panel.c"
#undef Panel

#define BASE 0xc6000000ULL
#define PAGES 8192

EFI_STATUS EFIAPI Panel(EFI_HANDLE parent, EFI_SYSTEM_TABLE *st) {
    static const CHAR16 vendor[] = L"Ubuntu distribution of EDK II";
    EFI_PHYSICAL_ADDRESS addr = BASE;
    if (!st->FirmwareVendor) return EFI_UNSUPPORTED;
    for (UINTN i = 0; i < sizeof(vendor)/sizeof(*vendor); i++)
        if (st->FirmwareVendor[i] != vendor[i]) return EFI_UNSUPPORTED;
    EFI_BOOT_SERVICES *s = st->BootServices;
    EFI_STATUS rc = s->AllocatePages(AllocateAddress, EfiReservedMemoryType, PAGES, &addr);
    if (EFI_ERROR(rc) || addr != BASE) return EFI_UNSUPPORTED;
    // Neither end may be available to a second caller.
    for (UINTN i = 0; i < 2; i++) {
        EFI_PHYSICAL_ADDRESS probe = BASE + i * (PAGES-1) * 4096;
        rc = s->AllocatePages(AllocateAddress, EfiLoaderData, 1, &probe);
        if (!EFI_ERROR(rc)) return EFI_UNSUPPORTED;
    }
    // The checked synthetic tree is 366 bytes. Mark a separate page in
    // its 2 MiB allocation, outside both checked payloads.
    *(volatile UINT64 *)(UINTN)(BASE + 4096) = 0x51454d5552535631ULL;
    return OriginalPanel(parent, st);
}
