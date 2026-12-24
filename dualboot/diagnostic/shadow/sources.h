/* SPDX-License-Identifier: GPL-2.0-only */
/* Validated original DT only, never the replacement Linux DT. */
static u32 muyu_tree_sources(const void *tree)
{
	int n, node, rc;
	const u8 *p;
	u32 flags = 1;
	static const char keys[][40] = {
		"slot_suffix", "slot", "mode", "force_normal_boot", "android_dt_dir",
		"fstab_suffix", "hardware", "bootdevice", "boot_devices", "boot_device",
		"super_partition",
	};

	node = fdt_path_offset(tree, "/firmware/android");
	if (node == -FDT_ERR_NOTFOUND)
		return flags;
	if (node < 0)
		return flags | 0x8000;
	flags |= 2;
	p = fdt_getprop(tree, node, "compatible", &n);
	if (p && n == sizeof("android,firmware") && rd_eq(p, "android,firmware", n))
		flags |= 4;
	if (!p && n != -FDT_ERR_NOTFOUND)
		flags |= 0x8000;
	rc = fdt_path_offset(tree, "/firmware/android/fstab");
	if (rc >= 0)
		flags |= 8;
	else if (rc != -FDT_ERR_NOTFOUND)
		flags |= 0x8000;
	for (u32 i = 0; i < sizeof(keys) / sizeof(*keys); ++i) {
		if (fdt_getprop(tree, node, keys[i], &n))
			flags |= 1U << (4 + i);
		else if (n != -FDT_ERR_NOTFOUND)
			flags |= 0x8000;
	}
	return flags;
}

/* Conservative presence test. Even a substring in a value is reported.
 * No addresses, strings, individual identifiers or input hashes are logged. */
static u32 muyu_cmd_sources(const u8 *p, u32 size)
{
	static const char keys[][40] = {
		"androidboot.slot", "androidboot.mode", "androidboot.force_normal_boot",
		"androidboot.android_dt_dir", "androidboot.fstab_suffix", "androidboot.hardware=",
		"androidboot.bootdevice", "androidboot.boot_device", "androidboot.super_partition",
		"androidboot.recovery", "skip_initramfs", "rdinit=", "bootconfig=",
	};
	u32 flags = 1;

	for (u32 i = 0; i < size; ++i) {
		if (!p[i])
			flags |= 0x8000;
		if (p[i] != 'a' && p[i] != 's' && p[i] != 'r' && p[i] != 'b')
			continue;
		for (u32 j = 0; j < sizeof(keys) / sizeof(*keys); ++j) {
			u32 n = 0;

			while (keys[j][n])
				++n;
			if (n <= size - i && rd_eq(p + i, keys[j], n))
				flags |= 1U << (1 + j);
		}
	}
	return flags;
}
