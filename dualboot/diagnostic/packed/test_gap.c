// SPDX-License-Identifier: MIT
#define main test_m22
#include "test_parts.c"
#undef main
#include "gap.h"

int main(void)
{
    u8 *p = mmap(NULL, CAP, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    u8 header[205];
    const u32 gaps[] = {0, 1, 1142, 1143, 1144, 32767, 32768};
    assert(p != MAP_FAILED && fread(p, 1, S+P, stdin) == S+P && getchar()==EOF);
    memcpy(header, p+S, P);
    for (unsigned j = 0; j < sizeof(gaps)/sizeof(*gaps); ++j) {
        u32 gap = gaps[j], body = S + gap, n = 2096;
        memset(p+S, 0, gap);
        memset(p+body, '\n', n);
        memcpy(p+body, header, P);
        memcpy(p+body+P+1, slot, sizeof(slot)-1);
        for (unsigned k = 0; k <= 3; ++k) {
            u32 size = finish(p, body, n, k), flags = rd_check(p, size);
            u32 want = gap | (n << 15) | ((u32)!!gap << 30) | ((u32)(gap==1143) << 31);
            assert(flags == (gap ? 31 : 95));
            assert(rd_gap(p, size, flags) == (gap > 32767 ? 0 : want));
            for (unsigned bit = 0; bit < 5; ++bit)
                assert(!rd_gap(p, size, flags ^ (1U << bit)));
            if (gap > 0 && gap <= 32767) {
                p[body-1] = 42;
                assert(rd_gap(p,size,flags) == (want ^ (1U << 30)));
                p[body-1] = 0;
            }
            p[body+n+8] ^= 1;
            assert(!rd_gap(p,size,flags));
            p[body+n+8] ^= 1;
            memset(p+body+n, 0xff, 4);
            assert(!rd_gap(p,size,flags));
        }
    }
    assert(!rd_gap(p, 0, 31) && !rd_gap(p, S+19, 31) && !rd_gap(p, 31U<<20, 31));
    assert(!rd_gap(NULL, S+4096, 0));
    puts("PASS 28 geometry cases, zero and nonzero, invalid trailer, length and flags");
    return munmap(p,CAP);
}
