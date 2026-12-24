/* SPDX-License-Identifier: GPL-2.0-only */
/* Measure ordinary flat Android keys only. Never expose values. This is an
 * observation, not a parser for making boot decisions or changing state. */
static int mode_match(const u8 *p, u32 n, const char *s)
{
	u32 i = 0;

	while (i < n && s[i]) {
		if ((u8)s[i] != p[i])
			return 0;
		++i;
	}
	return i == n && !s[i];
}

static u32 mode_flags(const u8 *p, u32 n, int cfg)
{
	u32 mask = 1, i = 0;

	while (i < n) {
		u32 k, len, v, size, bit = 0;
		int quoted = 0;

		while (i < n && (rd_blank(p[i]) || p[i] == '\r' || p[i] == '\n'))
			i++;
		if (i == n)
			break;
		k = i;
		while (i < n && p[i] != '=' && !rd_blank(p[i]) &&
		       p[i] != '\r' && p[i] != '\n') {
			if (!p[i] || p[i] == '"' || p[i] == '\'')
				mask |= 0x4000;
			i++;
		}
		len = i - k;
		if (cfg)
			while (i < n && rd_blank(p[i]))
				i++;
		v = i;
		if (i < n && p[i] == '=') {
			i++;
			if (cfg)
				while (i < n && rd_blank(p[i]))
					i++;
			v = i;
			while (i < n && p[i] != '\n' && p[i] != '\r') {
				if (!quoted && !cfg && rd_blank(p[i]))
					break;
				if (!p[i] || p[i] == '\\' || p[i] == '\'')
					mask |= 0x4000;
				if (p[i] == '"')
					quoted ^= 1;
				i++;
			}
		} else if (cfg) {
			mask |= 0x4000;
		}
		size = i - v;
		if (!len || quoted)
			mask |= 0x4000;
		while (size && rd_blank(p[v+size-1]))
			size--;
		if (size >= 2 && p[v] == '"' && p[v+size-1] == '"') {
			v++;
			size -= 2;
		}

#define MODE_KEY(x) mode_match(p + k, len, x)
#define MODE_VALUE(x) mode_match(p + v, size, x)
		if (MODE_KEY("androidboot.force_normal_boot")) {
			bit = 2;
			if (MODE_VALUE("1"))
				mask |= 4;
		} else if (MODE_KEY("androidboot.mode")) {
			bit = 8;
			if (MODE_VALUE("normal"))
				mask |= 16;
			if (MODE_VALUE("charger"))
				mask |= 32;
			if (MODE_VALUE("recovery"))
				mask |= 64;
		} else if (MODE_KEY("androidboot.bootdevice")) {
			bit = 128;
		} else if (MODE_KEY("androidboot.boot_devices")) {
			bit = 256;
		} else if (MODE_KEY("androidboot.android_dt_dir")) {
			bit = 512;
		} else if (MODE_KEY("androidboot.slot_suffix")) {
			bit = 1024;
		} else if (MODE_KEY("init") || MODE_KEY("rdinit")) {
			bit = 2048;
		} else if (MODE_KEY("root")) {
			bit = 4096;
		} else if (MODE_KEY("skip_initramfs") || MODE_KEY("recovery")) {
			bit = 8192;
		}
#undef MODE_KEY
#undef MODE_VALUE
		if (bit & mask)
			mask |= 0x8000;
		mask |= bit;
	}
	return mask;
}
