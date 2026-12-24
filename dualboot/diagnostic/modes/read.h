/* SPDX-License-Identifier: GPL-2.0-only */
/* Only invoked for a pair already validated at entry and compared after EFI. */
static void muyu_modes(u64 *a)
{
	const void *tree = (const void *)a[1];
	const u8 *rd = (const u8 *)a[3], *p;
	u32 cmd_bits = 0, cfg_bits = 0, size = a[4];
	int node, n = 0;

	if ((a[7] >> 32) || (a[8] >> 32) || fdt_check_header(tree) ||
	    fdt_totalsize(tree) != a[2])
		return;
	node = fdt_path_offset(tree, "/chosen");
	if (node < 0)
		return;
	p = fdt_getprop(tree, node, "bootargs", &n);
	if (p && n > 0 && n <= 32768 && !p[n-1]) {
		a[7] |= (u64)n << 32;
		cmd_bits = mode_flags(p, n-1, 0);
	}
	/* Limit inspection to the known unpadded trailer layout, checked by
	 * rd_check including its checksum. No search in the archives. */
	if ((a[14] & 0x10000) && size >= 20 &&
	    rd_eq(rd + size - 12, "#BOOTCONFIG\n", 12)) {
		u32 len = rd_le32(rd + size - 20);

		if (len && len <= 32767 && len <= size - 20)
			cfg_bits = mode_flags(rd + size - 20 - len, len, 1);
	}
	a[8] |= ((u64)cmd_bits << 32) | ((u64)cfg_bits << 48);
}
