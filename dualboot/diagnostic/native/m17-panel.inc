/* SPDX-License-Identifier: GPL-2.0-only */
/* Two persistent 4x lines right of the 8x stage. Only use the existing
 * reserved top 256 rows on the known panel. */
static void muyu_detail(const char *s, size_t n)
{
	unsigned int y, dy, x, row = s[0] == '!' ? 128 : 0;
	unsigned int count = strnchrnul(s + 1, n - 1, '\n') - (s + 1);

	if (!count || count > 40)
		return;
	for (y = 0; y < 32; ++y) {
		u32 *dst = efi_earlycon_map((row + y * 4) * 12800, 4 * 12800);

		if (!dst)
			return;
		for (dy = 0; dy < 4; ++dy) {
			for (x = 0; x < 64 * count; ++x) {
				unsigned int c = (u8)s[1 + x / 64];
				const u8 *data = font->data;
				u8 bits = data[c * 64 + y * 2 + ((x / 32) & 1)];

				dst[dy * 3200 + 320 + x] = bits & (0x80 >> ((x / 4) & 7)) ?
					0x00ffcc33 : 0x0012110e;
			}
		}
		efi_earlycon_unmap(dst, 4 * 12800);
	}
	wmb();
}
