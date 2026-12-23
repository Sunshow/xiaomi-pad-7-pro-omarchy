// SPDX-License-Identifier: GPL-2.0-only
#include "muyu-digits.h"

extern u32 muyu_ticket;
static bool panel_valid;

static void panel_before_exit(void)
{
	efi_guid_t guid = EFI_GRAPHICS_OUTPUT_PROTOCOL_GUID;
	efi_graphics_output_protocol_t *gop = NULL;
	efi_graphics_output_protocol_mode_t *m;
	efi_graphics_output_mode_info_t *i;

	if (efi_bs_call(locate_protocol, &guid, NULL, (void **)&gop) != EFI_SUCCESS ||
	    !gop || !gop->mode)
		return;
	m = gop->mode;
	i = m->info;
	panel_valid = i && m->size_of_info >= sizeof(*i) &&
		m->frame_buffer_base == PANEL_BASE &&
		m->frame_buffer_size == PANEL_STEP * PANEL_HEIGHT &&
		i->horizontal_resolution == PANEL_WIDTH &&
		i->vertical_resolution == PANEL_HEIGHT &&
		i->pixels_per_scan_line == PANEL_WIDTH &&
		i->pixel_format == PIXEL_BGR_RESERVED_8BIT_PER_COLOR;
}

void muyu_native(u32 step);

/* Invoked while the original identity mapping is still active. The EFI stub
 * may have relocated the target. Steps 6 and 7 use only target-relative data. */
noinline void muyu_native(u32 step)
{
	if (step == 5 ? !panel_valid :
	    (step < 6 || step > 7 || READ_ONCE(muyu_ticket) != TICKET_OPEN))
		return;
	for (unsigned int y = 0; y < 680; y++) {
		volatile u32 *line = (volatile u32 *)(PANEL_FIRST + y * PANEL_STEP);

		for (unsigned int x = 0; x < 960; x++)
			line[x] = panel_pixel(step, x, y);
	}
	panel_pause();
}

static void panel_after_exit(unsigned long kernel_addr)
{
	unsigned long offset = (unsigned long)&muyu_ticket - (unsigned long)_text;
	u32 *target;

	if (!panel_valid)
		return;
	muyu_native(5);
	/* Only enable the native probes in this kernel's initialized data.
	 * Do not use the stub's BSS for passing state across relocation. */
	if (offset < (unsigned long)__inittext_end - (unsigned long)_text ||
	    offset > (unsigned long)_edata - (unsigned long)_text - sizeof(u32) ||
	    kernel_addr > ULONG_MAX - offset - sizeof(u32))
		return;
	target = (u32 *)(kernel_addr + offset);
	if (READ_ONCE(*target) == TICKET_CLOSED)
		WRITE_ONCE(*target, TICKET_OPEN);
}
