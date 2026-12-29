/* SPDX-License-Identifier: MIT */
#include <assert.h>
#include <stdio.h>
#include <string.h>
#define __init
#include "record_m28.h"

int main(void)
{
    unsigned char raw[MC_TOTAL], saved[MC_TOTAL], out[MC_TOTAL + 2], compat[MC_TOTAL];
    unsigned total = 0, passed = 0, duplicate = 0;
    int expected;
    while ((expected = getchar()) != EOF) {
        unsigned detail = 0;
        assert(fread(raw, 1, MC_TOTAL, stdin) == MC_TOTAL);
        memcpy(saved, raw, MC_TOTAL);
        memset(out, 0x5a, sizeof(out));
        assert(mc_trial_detail(raw, MC_TOTAL, raw, MC_TOTAL, &detail) == MC_SPAN);
        assert(mc_trial_detail(raw, MC_TOTAL, raw + 1, MC_TOTAL, &detail) == MC_SPAN);
        assert(mc_trial_detail(raw, MC_TOTAL - 1, out, MC_TOTAL, &detail) == MC_SPAN);
        assert(mc_trial_detail(raw, MC_TOTAL, out, MC_TOTAL - 1, &detail) == MC_SPAN);
        memset(compat, 0x33, sizeof(compat));
        unsigned result = mc_trial_detail(raw, MC_TOTAL, out + 1, MC_TOTAL, &detail);
        unsigned legacy = mc_trial(raw, MC_TOTAL, compat, MC_TOTAL);
        if (result != (unsigned)expected || legacy != result) {
            fprintf(stderr, "vector %u expected %d got %u\n", total, expected, result);
            return 1;
        }
        assert(!memcmp(raw, saved, MC_TOTAL));
        assert(out[0] == 0x5a && out[MC_TOTAL + 1] == 0x5a);
        if (result) {
            for (unsigned i = 1; i <= MC_TOTAL; ++i) assert(out[i] == 0x5a);
            for (unsigned i = 0; i < MC_TOTAL; ++i) assert(compat[i] == 0x33);
            if (result == MC_DUPLICATE) {
                assert(detail != 0);
                ++duplicate;
            } else {
                assert(detail == 0);
            }
        } else {
            unsigned char target[MC_TOTAL];
            assert(fread(target, 1, MC_TOTAL, stdin) == MC_TOTAL);
            assert(!memcmp(out + 1, target, MC_TOTAL));
            assert(!memcmp(compat, target, MC_TOTAL));
            assert(detail == 0);
            ++passed;
        }
        ++total;
    }
    printf("PASS %u synthetic vectors; %u accepted exact copies; %u duplicate classifications\n",
           total, passed, duplicate);
    return total == 321 && passed == 260 && duplicate == 6 ? 0 : 1;
}
