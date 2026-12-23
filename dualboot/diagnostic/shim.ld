/* SPDX-License-Identifier: MIT */
ENTRY(start)
SECTIONS {
    . = 0;
    .stub : {
        KEEP(*(.text.entry))
        *(.text*) *(.rodata*)
        . = ALIGN(16);
        . += 0x4000; /* private stack */
        payload = .;
    }
    .writable : { *(.data*) *(.bss*) *(.got*) }
    ASSERT(SIZEOF(.writable) == 0, "unexpected mutable globals")
    ASSERT(SIZEOF(.stub) <= 0x18000, "diagnostic shim too large")
    /DISCARD/ : { *(.comment) *(.note*) *(.eh_frame*) }
}
