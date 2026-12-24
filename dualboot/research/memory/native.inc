// SPDX-License-Identifier: MIT
// QEMU virt and the pinned Ubuntu firmware only. Use the AArch64 Linux boot
// protocol in Documentation/arch/arm64/booting.rst. No EFI tree publication.
extern int retarget_pair(const void *, void *, unsigned, unsigned, unsigned long long,
                         unsigned, unsigned long long);
#define VM_KERNEL 0xb2000000ULL
#define VM_SYSTEM 0xb8000000ULL
#define VM_FDT    0xba000000ULL
#define VM_SPAN   0x22d0000U
#define VM_SIZE   35817984U
_Static_assert(VM_KERNEL + VM_SPAN <= 0xb6000000 && VM_SYSTEM >= 0xb8000000 &&
               VM_SYSTEM + EFI_PAGES_TO_SIZE(EFI_SIZE_TO_PAGES(VM_N)) <= VM_FDT &&
               sizeof(virtual_tree) <= 0x200000 && VM_SIZE <= VM_SPAN, "virtual ranges");

static _Alignas(16) UINT8 memory_map[65536];

// Nothing on the stack is needed once translation is off. Only private QEMU
// RAM and a single CPU are used. All arguments are 4 KiB aligned and each
// region includes the full last cache line.
extern __attribute__((noreturn)) void boot_virt(UINT64, UINT64, UINT64, UINT64, UINT64, UINT64);
__asm__(
".text\n.balign 16\nboot_virt:\n"
"  msr daifset, #15\n"
"  mrs x8, ctr_el0\n"
"  ubfx x8, x8, #16, #4\n"
"  mov x9, #4\n"
"  lsl x9, x9, x8\n"
"  mov x10, x0\n"
"  mov x11, x2\n"
"  mov x12, x4\n"
"1: dc cvac, x10\n  add x10, x10, x9\n  cmp x10, x1\n  b.lo 1b\n"
"2: dc cvac, x11\n  add x11, x11, x9\n  cmp x11, x3\n  b.lo 2b\n"
"3: dc cvac, x12\n  add x12, x12, x9\n  cmp x12, x5\n  b.lo 3b\n"
"  adr x10, boot_virt\n"
"  sub x11, x9, #1\n"
"  bic x10, x10, x11\n"
"  adr x11, 7f\n"
"4: dc cvac, x10\n  add x10, x10, x9\n  cmp x10, x11\n  b.lo 4b\n"
"  dsb sy\n  ic iallu\n  dsb sy\n  isb\n"
"  mov x12, x0\n  mov x0, x4\n  mov x1, xzr\n  mov x2, xzr\n  mov x3, xzr\n"
"  mrs x8, CurrentEL\n  cmp x8, #8\n  b.ne 5f\n"
"  mrs x9, sctlr_el2\n  bic x9, x9, #4\n  bic x9, x9, #1\n  msr sctlr_el2, x9\n"
"  isb\n  br x12\n"
"5: mrs x9, sctlr_el1\n  bic x9, x9, #4\n  bic x9, x9, #1\n  msr sctlr_el1, x9\n"
"  isb\n  br x12\n7:\n");

static EFI_STATUS finish(EFI_HANDLE self) {
    // EFI permits a stale key retry using only memory services. Do not
    // attempt to render the picker after the first ExitBootServices call.
    UINTN size = sizeof(memory_map), key, stride;
    UINT32 revision;
    EFI_STATUS rc = bs->GetMemoryMap(&size, (VOID *)memory_map, &key, &stride, &revision);
    if (EFI_ERROR(rc)) return rc;
    rc = bs->ExitBootServices(self, key);
    if (rc == EFI_INVALID_PARAMETER) {
        size = sizeof(memory_map);
        rc = bs->GetMemoryMap(&size, (VOID *)memory_map, &key, &stride, &revision);
        if (rc == EFI_SUCCESS) rc = bs->ExitBootServices(self, key);
    }
    if (rc != EFI_SUCCESS)
        for (;;) __asm__ volatile("wfe");
    boot_virt(VM_KERNEL, VM_KERNEL + VM_SPAN, VM_SYSTEM, VM_SYSTEM + VM_N,
              VM_FDT, VM_FDT + sizeof(virtual_tree));
}

static EFI_STATUS launch(EFI_SYSTEM_TABLE *st, EFI_HANDLE self, const UINT8 *raw) {
    UINT64 el;
    __asm__ volatile("mrs %0, CurrentEL" : "=r"(el));
    if (el != 4 && el != 8) return EFI_UNSUPPORTED;
    const UINT64 *head = (const UINT64 *)raw;
    if ((UINTN)raw % 8 || head[1] || head[2] != VM_SPAN || head[3] != 10 ||
        (UINT32)head[7] != 0x644d5241 || !fixture_matches())
        return EFI_COMPROMISED_DATA;
    const UINT64 address[] = {VM_KERNEL, VM_SYSTEM, VM_FDT};
    const UINTN pages[] = {VM_SPAN >> 12, EFI_SIZE_TO_PAGES(VM_N), 512};
    UINTN claimed = 0, size = VM_N;
    UINT32 crc;
    UINT8 *target = (UINT8 *)VM_SYSTEM;
    EFI_STATUS rc;
    while (claimed < 3) {
        EFI_PHYSICAL_ADDRESS at = address[claimed];
        rc = bs->AllocatePages(AllocateAddress, EfiLoaderData, pages[claimed], &at);
        if (EFI_ERROR(rc)) goto cleanup;
        if (at != address[claimed]) unsafe_return();
        bs->SetMem((VOID *)at, EFI_PAGES_TO_SIZE(pages[claimed]), 0);
        ++claimed;
    }
    bs->CopyMem((VOID *)VM_KERNEL, (VOID *)raw, VM_SIZE);
    if (EFI_ERROR(bs->CalculateCrc32((VOID *)VM_KERNEL, VM_SIZE, &crc)) || crc != 0xd0e4493aU ||
        !mc_equal((VOID *)VM_KERNEL, raw, VM_SIZE) ||
        EFI_ERROR(provide(&loader, &source.end, FALSE, &size, target)) || size != VM_N ||
        EFI_ERROR(bs->CalculateCrc32(target, VM_N, &crc)) || crc != EXPECTED_CRC ||
        !retarget_pair(lab_tree, handoff, sizeof(virtual_tree), 0x200000, (UINTN)original, VM_N, VM_SYSTEM) ||
        !fixture_matches()) {
        rc = EFI_COMPROMISED_DATA;
        goto cleanup;
    }
    note("vm: target verified, only two address values in DT copy replaced\r\n");
    // VM_PAUSE
    note("vm: arm64 Image handoff\r\n");
    rc = finish(self);
cleanup:
    while (claimed) {
        --claimed;
        bs->SetMem((VOID *)address[claimed], EFI_PAGES_TO_SIZE(pages[claimed]), 0);
        if (EFI_ERROR(bs->FreePages(address[claimed], pages[claimed]))) unsafe_return();
    }
    note("vm: native reservations released\r\n");
    return rc;
}
