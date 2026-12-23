/* SPDX-License-Identifier: GPL-2.0-only */
/* RAM-only diagnostic. Called from the EFI stub while its mapping is active. */
#define MUYU_WIDTH 3200U
#define MUYU_HEIGHT 2136U
#define MUYU_FB 0xe3940000ULL
#define MUYU_BYTES (MUYU_WIDTH * MUYU_HEIGHT * 4UL)

static bool muyu_mode(const efi_graphics_output_protocol_mode_t *m)
{
	const efi_graphics_output_mode_info_t *i;

	if (!m || !m->info || m->size_of_info < sizeof(*i) ||
	    m->frame_buffer_base != MUYU_FB || m->frame_buffer_size != MUYU_BYTES)
		return false;
	i = m->info;
	return i->horizontal_resolution == MUYU_WIDTH &&
	       i->vertical_resolution == MUYU_HEIGHT &&
	       i->pixels_per_scan_line == MUYU_WIDTH &&
	       i->pixel_format == PIXEL_BGR_RESERVED_8BIT_PER_COLOR;
}

/* One centered card. A new digit is visible for 0.8 s, including the final
 * handoff, without calling firmware after the memory map has been taken. */
static void muyu_draw(volatile u32 *pixels, unsigned int step)
{
	static const unsigned char digits[5][7] = {
		{  4, 12,  4,  4,  4,  4, 14 },
		{ 14, 17,  1,  2,  4,  8, 31 },
		{ 30,  1,  1, 14,  1,  1, 30 },
		{  2,  6, 10, 18, 31,  2,  2 },
		{ 31, 16, 16, 30,  1,  1, 30 }
	};
	const u32 bg = 0x101923, white = 0xf4f8ff, lit = 0x65e7c2;

	if (!pixels || step < 1 || step > 5)
		return;
	for (unsigned int y = 0; y < 680; y++) {
		volatile u32 *p = pixels + (728 + y) * MUYU_WIDTH + 1120;

		for (unsigned int x = 0; x < 960; x++) {
			u32 color = bg;

			if (x >= 320 && x < 640 && y >= 72 && y < 520 &&
			    (digits[step - 1][(y-72)/64] & (16U >> ((x-320)/64))))
				color = white;
			if (x >= 188 && x < 772 && y >= 576 && y < 600 &&
			    (x-188)%120 < 104)
				color = (x-188)/120 < step ? lit : 0x344655;
			p[x] = color;
		}
	}
}
