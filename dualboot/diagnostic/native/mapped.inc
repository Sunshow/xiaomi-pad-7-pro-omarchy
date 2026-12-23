// SPDX-License-Identifier: GPL-2.0-only
#include <linux/io.h>
#include <asm/early_ioremap.h>
#include "muyu-digits.h"

u32 muyu_ticket __initdata = TICKET_CLOSED;

/* Once TTBRs have changed, never dereference the old physical address.
 * Up to 16 rows per mapping, below the 256 KiB arm64 early_ioremap limit. */
static noinline void __init muyu_mapped(u32 step)
{
	if (READ_ONCE(muyu_ticket) != TICKET_OPEN || step < 8 || step > 9)
		return;
	for (u32 y = 0; y < 680; y += 16) {
		u32 rows = min(16U, 680U - y);
		u32 bytes = (rows - 1) * PANEL_STEP + 960 * 4;
		void __iomem *p = early_ioremap(PANEL_FIRST + y * PANEL_STEP, bytes);

		if (!p)
			return;
		for (u32 r = 0; r < rows; r++)
			for (u32 x = 0; x < 960; x++)
				writel_relaxed(panel_pixel(step, x, y + r),
					       p + r * PANEL_STEP + x * 4);
		asm volatile("dsb sy" ::: "memory");
		early_iounmap(p, bytes);
	}
	panel_pause();
}
