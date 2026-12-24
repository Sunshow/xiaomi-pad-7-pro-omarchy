// SPDX-License-Identifier: MIT
// Offline only. stdin: vendor ramdisk + generic ramdisk + stock config prefix.
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/mman.h>

typedef uint8_t u8;
typedef uint32_t u32;
typedef uint64_t u64;

#include "measure.h"
#include "parts.h"

enum { V = 20026575, G = 2307770, S = V + G, P = 205, CAP = 24 << 20 };
static const char slot[] = "androidboot.slot_suffix = \"_b\"\n";
static const char normal[] = "androidboot.force_normal_boot=1\n";

static u32 finish(u8 *p, u32 body, u32 n, u32 pad)
{
	u32 sum = 0;

	assert(n + body + pad + 20 < CAP);
	for (u32 i = 0; i < n; i++)
		sum += p[body+i];
	memcpy(p + body+n, &n, 4);
	memcpy(p + body+n+4, &sum, 4);
	memcpy(p + body+n+8, "#BOOTCONFIG\n", 12);
	memset(p + body+n+20, 0, pad);
	return body+n+20+pad;
}

int main(void)
{
	u8 *p = mmap(NULL, CAP, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
	u32 n = P, len;

	assert(p != MAP_FAILED && fread(p, 1, S+P, stdin) == S+P && getchar() == EOF);
	p[S+n++] = '\n';
	memcpy(p+S+n, slot, sizeof(slot)-1);
	n += sizeof(slot)-1;
	memcpy(p+S+n, normal, sizeof(normal)-1);
	n += sizeof(normal)-1;
	for (u32 i = 0; i < 4; i++) {
		len = finish(p, S, n, i);
		assert(rd_check(p, len) == 127);
	}
	assert(muyu_valid_pair((const u64[24]){0}) == 0);
	len = finish(p, S, n, 0);
	for (int i = 0; i < 2; i++) {
		u32 at = i ? S-1 : V-1;
		p[at] ^= 1;
		assert(rd_check(p, len) == (127U ^ (2U << i)));
		p[at] ^= 1;
	}
	p[S] ^= 1;
	assert(!rd_check(p, len));
	assert(rd_check(p, finish(p, S, n, 0)) == (127 ^ 8));
	p[S] ^= 1;
	len = finish(p, S, n, 0);
	assert(!rd_check(p, len-1));
	assert(!rd_check(p, S+19));
	assert(!rd_check(p, 0));
	assert(!rd_check(p, 31U << 20));
	memset(p+S+n, 0xff, 4);
	assert(!rd_check(p, len));
	memcpy(p+S+n, slot, sizeof(slot)-1);
	assert(rd_check(p, finish(p, S, n+sizeof(slot)-1, 0)) == (127 ^ 16));
	p[S+P+1+sizeof(slot)-4] = 'a';
	assert(rd_check(p, finish(p, S, n, 0)) == (127 ^ 16));
	p[S+P+1+sizeof(slot)-4] = 'b';
	memmove(p+S+1, p+S, n);
	p[S] = 0;
	assert(rd_check(p, finish(p, S+1, n, 0)) == (127 ^ 64));
	assert(!rd_single((const u8 *)"a=\"x", 4, "a", 1, "x", 1));
	assert(!rd_single((const u8 *)"a = xy", 6, "a", 1, "x", 1));
	assert(!rd_single((const u8 *)"ba=x", 4, "a", 1, "x", 1));
	assert(!rd_single((const u8 *)"a=x\na=x", 7, "a", 1, "x", 1));
	assert(rd_single((const u8 *)"\ta = x ", 7, "a", 1, "x", 1));
	puts("PASS native ARM64, stock payload, 0-3 pad, both data flips, prefix, trailer, suffix, exact boundary");
	return munmap(p, CAP);
}
