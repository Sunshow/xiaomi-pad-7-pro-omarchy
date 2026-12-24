/* SPDX-License-Identifier: GPL-2.0-only */
/* Diagnostic only. Input has already passed the #M21 placement and CRC checks.
 * No raw data, addresses in text, or firmware-supplied hashes leave this parser.
 */
static u32 rd_le32(const u8 *p)
{
	return p[0] | ((u32)p[1] << 8) | ((u32)p[2] << 16) | ((u32)p[3] << 24);
}

static int rd_eq(const u8 *p, const char *s, u32 n)
{
	for (u32 i = 0; i < n; i++)
		if (p[i] != (u8)s[i])
			return 0;
	return 1;
}

static u32 rd_crc_bytes(const u8 *p, u32 size)
{
	u32 sum = ~0U;

	while (size--) {
		u32 v = *(const volatile u8 *)p++;

		__asm__ volatile (".arch_extension crc\n\tcrc32b %w0, %w0, %w1"
				  : "+r"(sum) : "r"(v));
	}
	return ~sum;
}

static int rd_blank(u8 c)
{
	return c == ' ' || c == '\t';
}

/* Return one only for an exact, single, flat entry. This is a shape check,
 * not a replacement for the kernel bootconfig parser.
 */
static u32 rd_single(const u8 *cfg, u32 len, const char *key, u32 klen,
		     const char *value, u32 vlen)
{
	u32 hits = 0;

	for (u32 i = 0; i < len;) {
		u32 end = i, start = i;
		int quoted;

		while (end < len && cfg[end] && cfg[end] != '\n' && cfg[end] != '\r')
			end++;
		i = end + 1;
		while (start < end && rd_blank(cfg[start]))
			start++;
		if (end - start < klen || !rd_eq(cfg + start, key, klen))
			continue;
		start += klen;
		if (start < end && !rd_blank(cfg[start]) && cfg[start] != '=')
			continue;
		while (start < end && rd_blank(cfg[start]))
			start++;
		if (start == end || cfg[start++] != '=')
			return 0;
		while (start < end && rd_blank(cfg[start]))
			start++;
		quoted = start < end && cfg[start] == '"';
		start += quoted;
		if (end - start < vlen || !rd_eq(cfg + start, value, vlen))
			return 0;
		start += vlen;
		if (quoted && (start == end || cfg[start++] != '"'))
			return 0;
		while (start < end && rd_blank(cfg[start]))
			start++;
		if (start != end || ++hits != 1)
			return 0;
	}
	return hits;
}

static u32 rd_check(const u8 *p, u32 size)
{
	const u32 vendor = 20026575, generic = 2307770;
	u32 pad = 0, n, sum = 0, body, flags = 0;
	const u8 *h, *cfg;

	if (size < vendor + generic + 20 || size > (30U << 20))
		return 0;
	for (; pad <= 3; pad++) {
		h = p + size - 20 - pad;
		if (rd_eq(h + 8, "#BOOTCONFIG\n", 12))
			break;
	}
	if (pad > 3)
		return 0;
	n = rd_le32(h);
	if (!n || n > 32767 || n > size - 20 - pad)
		return 0;
	cfg = h - n;
	for (u32 i = 0; i < n; i++)
		sum += cfg[i];
	if (sum != rd_le32(h + 4))
		return 0;
	flags = 1;
	if (n >= 205 && rd_crc_bytes(cfg, 205) == 0x5d186de7U)
		flags |= 8;
	if (rd_single(cfg, n, "androidboot.slot_suffix", sizeof("androidboot.slot_suffix") - 1,
		      "_b", 2))
		flags |= 16;
	if (rd_single(cfg, n, "androidboot.force_normal_boot",
		      sizeof("androidboot.force_normal_boot") - 1, "1", 1))
		flags |= 32;
	body = size - 20 - pad - n;
	if (body < vendor + generic)
		return flags;
	if (muyu_crc((u64)p, vendor) == 0x458cb6d8U)
		flags |= 2;
	/* No search for a partial match. Check only the documented boundary. */
	if (rd_crc_bytes(p + vendor, generic) == 0xf686d27fU)
		flags |= 4;
	if (body == vendor + generic)
		flags |= 64;
	return flags;
}
