// SPDX-License-Identifier: MIT
// QEMU virt + Ubuntu EDK II only. No board I/O. All addresses refer to
// pages allocated by the virtual machine's firmware for the emulated panel.
#include <Uefi.h>
#include <Guid/EventGroup.h>
#include <Protocol/GraphicsOutput.h>

#define WIDTH 3200
#define HEIGHT 2136
#define FB 0xe3940000ULL
#define BYTES (WIDTH * HEIGHT * 4)
#define EVENT_OFFSET 0x1b00000
static EFI_BOOT_SERVICES *bs;
static EFI_GRAPHICS_OUTPUT_MODE_INFORMATION info = {
    0, WIDTH, HEIGHT, PixelBlueGreenRedReserved8BitPerColor, {0}, WIDTH
};
static EFI_GRAPHICS_OUTPUT_PROTOCOL_MODE mode = {
    1, 0, &info, sizeof(info), FB, BYTES
};

static EFI_STATUS EFIAPI query(EFI_GRAPHICS_OUTPUT_PROTOCOL *self, UINT32 index,
        UINTN *size, EFI_GRAPHICS_OUTPUT_MODE_INFORMATION **out) {
    if (!self || !size || !out || index) return EFI_INVALID_PARAMETER;
    *size = sizeof(info);
    EFI_STATUS s = bs->AllocatePool(EfiBootServicesData, *size, (VOID **)out);
    if (!EFI_ERROR(s)) bs->CopyMem(*out, &info, *size);
    return s;
}

static EFI_STATUS EFIAPI set(EFI_GRAPHICS_OUTPUT_PROTOCOL *self, UINT32 index) {
    return self && !index ? EFI_SUCCESS : EFI_UNSUPPORTED;
}

// Only the video fill and zero-offset strip operations of the RAM / 05 UI.
static EFI_STATUS EFIAPI blit(EFI_GRAPHICS_OUTPUT_PROTOCOL *self,
        EFI_GRAPHICS_OUTPUT_BLT_PIXEL *src, EFI_GRAPHICS_OUTPUT_BLT_OPERATION op,
        UINTN sx, UINTN sy, UINTN dx, UINTN dy, UINTN w, UINTN h, UINTN delta) {
    if (!self || !src || !w || !h || sx || sy || delta ||
        dx >= WIDTH || dy >= HEIGHT || w > WIDTH - dx || h > HEIGHT - dy ||
        (op != EfiBltVideoFill && op != EfiBltBufferToVideo)) return EFI_UNSUPPORTED;
    EFI_GRAPHICS_OUTPUT_BLT_PIXEL *dst = (VOID *)(UINTN)FB;
    for (UINTN y = 0; y < h; ++y) {
        EFI_GRAPHICS_OUTPUT_BLT_PIXEL *line = dst + (dy + y) * WIDTH + dx;
        if (op == EfiBltVideoFill) {
            for (UINTN x = 0; x < w; ++x) line[x] = src[0];
        } else {
            bs->CopyMem(line, src + y * w, w * 4);
        }
    }
    return EFI_SUCCESS;
}

static EFI_GRAPHICS_OUTPUT_PROTOCOL gop = {query, set, blit, &mode};

static VOID EFIAPI leaving(EFI_EVENT ev, VOID *cookie) {
    (void)ev;
    *(volatile UINT32 *)cookie = 0x45585337;
}

__asm__(".section .rdata,\"dr\"\n.balign 16\nmenu_start:\n"
        ".incbin \"UniXNU.efi\"\nmenu_end:\n.text");
extern UINT8 menu_start[], menu_end[];

EFI_STATUS EFIAPI Panel(EFI_HANDLE parent, EFI_SYSTEM_TABLE *st) {
    static const CHAR16 vendor[] = L"Ubuntu distribution of EDK II";
    EFI_GUID proto = EFI_GRAPHICS_OUTPUT_PROTOCOL_GUID;
    EFI_GUID group = EFI_EVENT_GROUP_EXIT_BOOT_SERVICES;
    EFI_HANDLE device = NULL, child = NULL;
    EFI_EVENT event;
    EFI_PHYSICAL_ADDRESS addr = FB;
    VOID *other = NULL;
    if (!st->FirmwareVendor) return EFI_UNSUPPORTED;
    for (UINTN i = 0; i < sizeof(vendor)/sizeof(*vendor); i++)
        if (st->FirmwareVendor[i] != vendor[i]) return EFI_UNSUPPORTED;
    bs = st->BootServices;
    if (bs->LocateProtocol(&proto, NULL, &other) != EFI_NOT_FOUND)
        return EFI_UNSUPPORTED;
    EFI_STATUS s = bs->AllocatePages(AllocateAddress, EfiReservedMemoryType,
                                     EVENT_OFFSET / 4096 + 1, &addr);
    if (EFI_ERROR(s) || addr != FB) return EFI_UNSUPPORTED;
    VOID *flag = (VOID *)(UINTN)(addr + EVENT_OFFSET);
    *(volatile UINT32 *)flag = 0;
    s = bs->LoadImage(FALSE, parent, NULL, menu_start,
                      (UINTN)menu_end - (UINTN)menu_start, &child);
    if (EFI_ERROR(s)) return s;
    s = bs->CreateEventEx(EVT_NOTIFY_SIGNAL, TPL_CALLBACK, leaving, flag, &group, &event);
    if (EFI_ERROR(s)) return s;
    s = bs->InstallProtocolInterface(&device, &proto, EFI_NATIVE_INTERFACE, &gop);
    if (EFI_ERROR(s)) {
        bs->CloseEvent(event);
        return s;
    }
    s = bs->StartImage(child, NULL, NULL);
    // Never return to the dispatcher with callbacks into an unloaded application.
    for (;;) bs->Stall(1000000);
}
