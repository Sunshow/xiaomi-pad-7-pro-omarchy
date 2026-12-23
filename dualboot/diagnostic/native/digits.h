/* SPDX-License-Identifier: GPL-2.0-only */
/* One frame shared by the EFI and native paths. No use of firmware services. */
#define PANEL_WIDTH 3200U
#define PANEL_HEIGHT 2136U
#define PANEL_BASE 0xe3940000ULL
#define PANEL_STEP (PANEL_WIDTH * 4U)
#define PANEL_FIRST (PANEL_BASE + 728 * PANEL_STEP + 1120 * 4)
#define TICKET_CLOSED 0x4d385f30U
#define TICKET_OPEN   0x4d385f31U

static inline u32 panel_pixel(u32 step, u32 x, u32 y)
{
	static const unsigned char digits[5][7] = {
		{ 31, 16, 16, 30,  1,  1, 30 },
		{ 14, 16, 16, 30, 17, 17, 14 },
		{ 31,  1,  2,  4,  8,  8,  8 },
		{ 14, 17, 17, 14, 17, 17, 14 },
		{ 14, 17, 17, 15,  1,  1, 14 },
	};

	if (x >= 320 && x < 640 && y >= 72 && y < 520 &&
	    (digits[step - 5][(y - 72) / 64] & (16U >> ((x - 320) / 64))))
		return 0xf4f8ff;
	if (x >= 188 && x < 772 && y >= 576 && y < 600 && (x - 188) % 120 < 104)
		return (x - 188) / 120 <= step - 5 ? 0xffb36c : 0x344655;
	return 0x101923;
}

static inline void panel_pause(void)
{
	u64 freq, start, now;

	asm volatile("dsb sy" ::: "memory");
	asm volatile("mrs %0, cntfrq_el0" : "=r"(freq));
	if (!freq || freq > 1000000000)
		return;
	asm volatile("isb; mrs %0, cntvct_el0" : "=r"(start));
	for (unsigned int n = 0; n < 50000000; n++) {
		asm volatile("isb; mrs %0, cntvct_el0" : "=r"(now));
		if (now - start >= freq * 4 / 5)
			break;
	}
}
