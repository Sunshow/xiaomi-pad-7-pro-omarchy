// SPDX-License-Identifier: MIT
// In the QEMU-only launcher, obtain the entire target before publishing any
// pointer. Use the provider function locally. Never register a second source.
extern int retarget_pair(const void *, void *, unsigned, unsigned, unsigned long long,
                         unsigned, unsigned long long);

static EFI_STATUS launch(EFI_SYSTEM_TABLE *st, EFI_HANDLE child) {
    EFI_GUID fdt = FDT_TABLE_GUID;
    EFI_GUID li = EFI_LOADED_IMAGE_PROTOCOL_GUID, lf = EFI_LOAD_FILE2_PROTOCOL_GUID;
    EFI_LOADED_IMAGE_PROTOCOL *loaded;
    VOID *before = find_tree(st, &fdt);
    UINTN count = 0, size = 0;
    EFI_PHYSICAL_ADDRESS addr = 0;
    UINT32 check = 0;
    BOOLEAN claimed = FALSE, published = FALSE;
    EFI_STATUS rc = bs->HandleProtocol(child, &li, (VOID **)&loaded);
    if (EFI_ERROR(rc)) goto cleanup;
    if (EFI_ERROR(count_handles(&lf, NULL, &count)) || count) {
        rc = EFI_ALREADY_STARTED;
        goto cleanup;
    }
    loaded->LoadOptions = NULL;
    loaded->LoadOptionsSize = 0;
    rc = provide(&loader, &source.end, FALSE, &size, NULL);
    if (rc != EFI_BUFFER_TOO_SMALL || size != VM_N) {
        note("vm: could not size target\r\n");
        rc = EFI_DEVICE_ERROR;
        goto cleanup;
    }
    rc = bs->AllocatePages(AllocateAnyPages, EfiLoaderData, EFI_SIZE_TO_PAGES(VM_N), &addr);
    if (EFI_ERROR(rc)) goto cleanup;
    claimed = TRUE;
    if (addr < 0x40000000ULL || addr > 0x100000000ULL - VM_N ||
        !mc_separate(addr, VM_N, (UINTN)original, VM_N) ||
        !mc_separate(addr, VM_N, (UINTN)handoff, sizeof(handoff))) {
        rc = EFI_COMPROMISED_DATA;
        goto cleanup;
    }
    rc = provide(&loader, &source.end, FALSE, &size, (VOID *)(UINTN)addr);
    if (EFI_ERROR(rc) || size != VM_N) {
        note("vm: could not read target\r\n");
        rc = EFI_DEVICE_ERROR;
        goto cleanup;
    }
    if (CASE_ID == 3) ((UINT8 *)(UINTN)addr)[VM_FIRST + 4] ^= 1;
    if (EFI_ERROR(bs->CalculateCrc32((VOID *)(UINTN)addr, VM_N, &check)) || check != EXPECTED_CRC) {
        note("vm: target mismatch\r\n");
        rc = EFI_COMPROMISED_DATA;
        goto cleanup;
    }
    if (!retarget_pair(lab_tree, handoff, sizeof(handoff), sizeof(handoff), (UINTN)original,
                       CASE_ID == 4 ? VM_N - 1 : VM_N, addr) || !fixture_matches()) {
        note("vm: mismatch in original bounds\r\n");
        rc = EFI_COMPROMISED_DATA;
        goto cleanup;
    }
    note("vm: target verified, only two address values in DT copy replaced\r\n");
    rc = bs->InstallConfigurationTable(&fdt, handoff);
    if (EFI_ERROR(rc)) goto cleanup;
    published = TRUE;
    if (CASE_ID == 5 || find_tree(st, &fdt) != handoff ||
        EFI_ERROR(count_handles(&lf, NULL, &count)) || count || !fixture_matches()) {
        note("vm: abort after publication\r\n");
        rc = EFI_ABORTED;
        goto cleanup;
    }
    note("vm: start GKI\r\n");
    rc = bs->StartImage(child, NULL, NULL);
    if (!EFI_ERROR(rc)) rc = EFI_ABORTED;
cleanup:
    if (published && EFI_ERROR(bs->InstallConfigurationTable(&fdt, before))) unsafe_return();
    if (find_tree(st, &fdt) != before || !fixture_matches() ||
        EFI_ERROR(count_handles(&li, child, &count))) unsafe_return();
    if (count && EFI_ERROR(bs->UnloadImage(child))) unsafe_return();
    if (EFI_ERROR(count_handles(&li, child, &count)) || count) unsafe_return();
    if (claimed) {
        bs->SetMem((VOID *)(UINTN)addr, VM_N, 0);
        if (EFI_ERROR(bs->FreePages(addr, EFI_SIZE_TO_PAGES(VM_N)))) unsafe_return();
    }
    note("vm: restored prior tree and released target\r\n");
    return rc;
}
