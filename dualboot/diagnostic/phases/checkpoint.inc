// SPDX-License-Identifier: GPL-2.0-only

#include "muyu-display.h"

static volatile u32 *muyu_pixels;

/* Only use the single verified panel, never a guessed framebuffer. */
noinline void muyu_checkpoint(unsigned int step)
{
	if (step == 1 || step == 3 || step == 4) {
		efi_guid_t guid = EFI_GRAPHICS_OUTPUT_PROTOCOL_GUID;
		efi_graphics_output_protocol_t *gop = NULL;

		muyu_pixels = NULL;
		if (efi_bs_call(locate_protocol, &guid, NULL, (void **)&gop) == EFI_SUCCESS &&
		    gop && muyu_mode(gop->mode))
			muyu_pixels = (volatile u32 *)(unsigned long)MUYU_FB;
	}
	if (muyu_pixels) {
		u64 freq, start, now;

		muyu_draw(muyu_pixels, step);
		asm volatile("dsb sy" ::: "memory");
		asm volatile("mrs %0, cntfrq_el0" : "=r"(freq));
		if (!freq || freq > 1000000000)
			return;
		asm volatile("isb; mrs %0, cntvct_el0" : "=r"(start));
		for (unsigned int n = 0; n < 50000000; ++n) {
			asm volatile("isb; mrs %0, cntvct_el0" : "=r"(now));
			if ((now - start) >= freq * 4 / 5)
				break;
		}
	}
}
