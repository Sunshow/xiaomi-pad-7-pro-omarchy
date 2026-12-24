// SPDX-License-Identifier: MIT
// For the Ubuntu QEMU fixture only. All published pointers must be cleared
// before this application can be unloaded. No action after ExitBootServices.
static VOID *find_tree(EFI_SYSTEM_TABLE *st, EFI_GUID *id) {
    for (UINTN i = 0; i < st->NumberOfTableEntries; ++i) {
        EFI_CONFIGURATION_TABLE *t = &st->ConfigurationTable[i];
        UINTN k = 0;
        while (k < sizeof(*id) && ((UINT8 *)id)[k] == ((UINT8 *)&t->VendorGuid)[k]) ++k;
        if (k == sizeof(*id)) return t->VendorTable;
    }
    return NULL;
}

static EFI_STATUS count_handles(EFI_GUID *id, EFI_HANDLE wanted, UINTN *found) {
    UINTN n = 0;
    EFI_HANDLE *handles = NULL;
    *found = 0;
    EFI_STATUS rc = bs->LocateHandleBuffer(ByProtocol, id, NULL, &n, &handles);
    if (rc == EFI_NOT_FOUND) return EFI_SUCCESS;
    if (EFI_ERROR(rc)) return rc;
    for (UINTN i = 0; i < n; ++i)
        if (!wanted || handles[i] == wanted) ++*found;
    bs->FreePool(handles);
    return EFI_SUCCESS;
}

static VOID unsafe_return(VOID) {
    note("vm: failed to detach test resources\r\n");
    // Refuse to release the application while firmware still refers to it.
    for (;;) bs->Stall(1000000);
}

static EFI_STATUS launch(EFI_SYSTEM_TABLE *st, EFI_HANDLE child) {
    EFI_GUID fdt = FDT_TABLE_GUID, dp = EFI_DEVICE_PATH_PROTOCOL_GUID;
    EFI_GUID li = EFI_LOADED_IMAGE_PROTOCOL_GUID, lf = EFI_LOAD_FILE2_PROTOCOL_GUID;
    EFI_LOADED_IMAGE_PROTOCOL *loaded;
    EFI_HANDLE dev = NULL;
    VOID *before = find_tree(st, &fdt);
    BOOLEAN replaced = FALSE, installed = FALSE;
    UINTN count = 0;
    EFI_STATUS rc = bs->HandleProtocol(child, &li, (VOID **)&loaded);
    if (EFI_ERROR(rc)) goto cleanup;
    if (EFI_ERROR(count_handles(&lf, NULL, &count)) || count) {
        rc = EFI_ALREADY_STARTED;
        goto cleanup;
    }
    loaded->LoadOptions = NULL;
    loaded->LoadOptionsSize = 0;
    if (FAULT == 1) { rc = EFI_ABORTED; goto cleanup; }
    rc = bs->InstallConfigurationTable(&fdt, lab_tree);
    if (EFI_ERROR(rc)) goto cleanup;
    replaced = TRUE;
    note("vm: tree installed\r\n");
    if (FAULT == 2) { rc = EFI_ABORTED; goto cleanup; }
    rc = bs->InstallMultipleProtocolInterfaces(&dev, &dp, &source, &lf, &loader, NULL);
    if (EFI_ERROR(rc)) goto cleanup;
    installed = TRUE;
    note("vm: ramdisk registered\r\n");
    if (FAULT == 3) { rc = EFI_ABORTED; goto cleanup; }
    if (FAULT == 0) note("vm: start GKI\r\n");
    else note("vm: start test child\r\n");
    rc = bs->StartImage(child, NULL, NULL);
    // A successful return also means no OS took over. Restore the picker.
    if (!EFI_ERROR(rc)) {
        note("vm: success without takeover\r\n");
        rc = EFI_ABORTED;
    }
cleanup:
    if (installed && EFI_ERROR(bs->UninstallMultipleProtocolInterfaces(
            dev, &dp, &source, &lf, &loader, NULL))) unsafe_return();
    if (replaced && EFI_ERROR(bs->InstallConfigurationTable(&fdt, before))) unsafe_return();
    // A normally returning application has already been unloaded by EDK II.
    // Do not dereference or unload its old handle in that case.
    if (EFI_ERROR(count_handles(&li, child, &count))) unsafe_return();
    if (count && EFI_ERROR(bs->UnloadImage(child))) unsafe_return();
    if (find_tree(st, &fdt) != before || !fixture_matches() ||
        EFI_ERROR(count_handles(&li, child, &count)) || count ||
        (installed && (EFI_ERROR(count_handles(&lf, dev, &count)) || count ||
                       EFI_ERROR(count_handles(&dp, dev, &count)) || count))) unsafe_return();
    note("vm: restored prior tree, protocols and child detached\r\n");
    return rc;
}
