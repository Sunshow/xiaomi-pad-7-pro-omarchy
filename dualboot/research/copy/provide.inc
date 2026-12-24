// SPDX-License-Identifier: MIT
// QEMU only. Original input is reconstructed from pinned synthetic archives.
#include "record.h"
#define VM_N 22337604U
#define VM_FIRST 20026575U
#define VM_SECOND 2307770U
#define VM_GAP 2374U
#define VM_BODY (VM_FIRST + VM_SECOND + VM_GAP)
_Static_assert(VM_BODY + MC_TOTAL == VM_N, "layout");

extern UINT8 lab_tree_end[];
static UINT8 *original;
static EFI_LOAD_FILE2_PROTOCOL loader;

static BOOLEAN fixture_matches(VOID) {
    UINT32 crc = 0;
    if ((UINTN)lab_tree_end - (UINTN)lab_tree != sizeof(virtual_tree) ||
        !mc_equal(lab_tree, virtual_tree, sizeof(virtual_tree)) ||
        !original || EFI_ERROR(bs->CalculateCrc32(original, VM_N, &crc)) || crc != VM_CRC)
        return FALSE;
    for (UINTN i = VM_FIRST + VM_SECOND; i < VM_BODY; ++i)
        if (original[i]) return FALSE;
    return TRUE;
}

static EFI_STATUS EFIAPI provide(EFI_LOAD_FILE2_PROTOCOL *self, EFI_DEVICE_PATH_PROTOCOL *path,
                                  BOOLEAN policy, UINTN *size, VOID *dest) {
    UINT8 *dst = dest;
    if (self != &loader || !path || !size || policy || path->Type != END_DEVICE_PATH_TYPE ||
        path->SubType != END_ENTIRE_DEVICE_PATH_SUBTYPE || path->Length[0] != 4 || path->Length[1])
        return EFI_INVALID_PARAMETER;
    if (!dst || *size < VM_N) {
        *size = VM_N;
        return EFI_BUFFER_TOO_SMALL;
    }
    if (!mc_separate((UINTN)dst, VM_N, (UINTN)original, VM_N) ||
        !mc_separate((UINTN)dst, VM_N, (UINTN)lab_tree, sizeof(virtual_tree)) ||
        !mc_separate((UINTN)dst, VM_N, (UINTN)lab_rd, 473417) ||
        !mc_separate((UINTN)dst, VM_N, (UINTN)size, sizeof(*size)) || !fixture_matches())
        return EFI_COMPROMISED_DATA;
    if (mc_trial(original + VM_BODY, MC_TOTAL, dst + VM_BODY, MC_TOTAL))
        return EFI_COMPROMISED_DATA;
    bs->CopyMem(dst, original, VM_BODY);
    if (!mc_equal(dst, original, VM_BODY) || !fixture_matches() ||
        !mc_equal(original + VM_BODY, lab_rd + (473417 - MC_TOTAL), MC_TOTAL))
        return EFI_COMPROMISED_DATA;
    *size = VM_N;
    note("vm: separate A input, B fixture preserved\r\n");
    note("vm: 22336719 prefix bytes equal, tree and original trailer unchanged\r\n");
    return EFI_SUCCESS;
}

static EFI_STATUS attempt(EFI_HANDLE self, EFI_SYSTEM_TABLE *st);
static EFI_STATUS assemble(EFI_HANDLE self, EFI_SYSTEM_TABLE *st) {
    UINTN used = (UINTN)lab_end - (UINTN)lab_rd;
    unsigned where;
    if (used != 473417 || EFI_ERROR(bs->AllocatePool(EfiLoaderData, VM_N, (VOID **)&original)))
        return EFI_OUT_OF_RESOURCES;
    bs->SetMem(original, VM_N, 0);
    bs->CopyMem(original, lab_rd, 115);
    bs->CopyMem(original + VM_FIRST, lab_rd + 115, used - 115 - MC_TOTAL);
    bs->CopyMem(original + VM_BODY, lab_rd + used - MC_TOTAL, MC_TOTAL);
#ifdef VM_DIRTY
    original[VM_BODY - 1] = 1;
#endif
    EFI_STATUS rc = EFI_COMPROMISED_DATA;
    if (fixture_matches() && !mc_scan(original + VM_BODY, MC_TOTAL, 'b', &where)) {
        note("vm: B fixture verified\r\n");
        rc = attempt(self, st);
    } else {
        note("vm: refused before load\r\n");
    }
    bs->SetMem(original, VM_N, 0);
    if (EFI_ERROR(bs->FreePool(original))) return EFI_DEVICE_ERROR;
    original = NULL;
    note("vm: scratch released\r\n");
    return rc;
}
