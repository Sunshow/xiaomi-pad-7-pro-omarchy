/* SPDX-License-Identifier: GPL-2.0-only */
/* Called only after both CRCs and the #M22 component and trailer checks.
 * Report sizes and padding only. Never log the configuration or its checksum.
 */
static u32 rd_gap(const u8 *p, u32 size, u32 parts)
{
	const u32 end = 20026575U + 2307770U;
	u32 pad, len, gap, zero = 1;

	if ((parts & 31) != 31 || size < end + 20 || size > (30U << 20))
		return 0;
	for (pad = 0; pad <= 3; pad++) {
		const u8 *h = p + size - 20 - pad;

		if (!rd_eq(h + 8, "#BOOTCONFIG\n", 12))
			continue;
		len = rd_le32(h);
		if (!len || len > 32767 || len + pad > size - end - 20)
			return 0;
		gap = size - end - 20 - pad - len;
		if (gap > 32767)
			return 0;
		for (u32 i = 0; i < gap; i++)
			if (p[end + i])
				zero = 0;
		return gap | (len << 15) | ((zero && gap) ? 1U << 30 : 0) |
		       ((end + gap) % 4096 == 0 ? 1U << 31 : 0);
	}
	return 0;
}
