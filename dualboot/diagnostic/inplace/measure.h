/* SPDX-License-Identifier: MIT */
/* Arm64, little endian. Only use with both prevalidated spans. */
static int muyu_valid_pair(const u64 *a)
{
	const u64 lo = 0xb6000000ULL, hi = 0xb8000000ULL;

	return a[5] == (0x000342422d2d5959ULL | ((a[4] >> 20) << 56)) &&
	       !a[6] && a[1] >= lo && a[1] < hi && !(a[1] & 7) &&
	       a[2] >= 40 && a[2] <= (2U << 20) && a[2] <= hi - a[1] &&
	       a[3] >= a[1] + a[2] && a[3] < hi && !(a[3] & 4095) &&
	       a[4] >= 20 && a[4] <= (30U << 20) && a[4] <= hi - a[3];
}

/* ARM CRC32 (IEEE). Detect accidental changes only. Do not print CRCs. */
static u32 muyu_crc(u64 pa, u64 size)
{
	typedef u64 alias64 __attribute__((may_alias));
	u32 sum = ~0U;

	for (; size >= 8; size -= 8, pa += 8) {
		u64 v = *(const volatile alias64 *)pa;
		__asm__ volatile (".arch_extension crc\n\tcrc32x %w0, %w0, %1"
				  : "+r"(sum) : "r"(v));
	}
	for (; size; size--, pa++) {
		u32 v = *(const volatile unsigned char *)pa;
		__asm__ volatile (".arch_extension crc\n\tcrc32b %w0, %w0, %w1"
				  : "+r"(sum) : "r"(v));
	}
	return ~sum;
}
