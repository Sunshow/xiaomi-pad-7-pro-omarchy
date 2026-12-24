/* SPDX-License-Identifier: GPL-2.0-only */
/* Never import the tree as boot options. Return only bounded classifications.
 * This header also builds against the Linux tools/bootconfig implementation.
 */
static unsigned int __init muyu_field(const char *key, const char *a,
				     const char *b, const char *c)
{
	struct xbc_node *v = NULL;
	const char *s = xbc_find_value(key, &v);

	if (!s)
		return 0;
	if (!v || !*s || xbc_node_is_array(v))
		return 5;
	if (a && !strcmp(s, a))
		return 1;
	if (b && !strcmp(s, b))
		return 2;
	if (c && !strcmp(s, c))
		return 3;
	return 4;
}

/* Bits 0..2 are force, 3..5 slot, 6..8 mode. Bits 9..14 report
 * recognized names/availability. Bit 15 means parsing succeeded.
 * Bit 16 means an attempt was made. This never authorizes booting. */
static unsigned int __init muyu_summary(const char *data, size_t n)
{
	unsigned int out = 0x10000;

	if (!data || !n || n > 865)
		return 0;
	if (xbc_init(data, n, NULL, NULL) <= 0)
		return out;
	out |= 0x8000;
	out |= muyu_field("androidboot.force_normal_boot", "0", "1", NULL);
	out |= muyu_field("androidboot.slot_suffix", "_a", "_b", NULL) << 3;
	out |= muyu_field("androidboot.mode", "normal", "charger", "recovery") << 6;
	if (muyu_field("androidboot.boot_devices", NULL, NULL, NULL) == 4)
		out |= 1U << 9;
	if (muyu_field("androidboot.boot_device", NULL, NULL, NULL) == 4)
		out |= 1U << 10;
	if (muyu_field("androidboot.bootdevice", NULL, NULL, NULL) == 4)
		out |= 1U << 11;
	if (muyu_field("androidboot.hardware", "qcom", NULL, NULL) == 1)
		out |= 1U << 12;
	if (muyu_field("androidboot.fstab_suffix", "qcom", NULL, NULL) == 1)
		out |= 1U << 13;
	if (xbc_find_node("kernel") || xbc_find_node("init"))
		out |= 1U << 14;
	xbc_exit();
	return out;
}
