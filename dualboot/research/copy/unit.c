// SPDX-License-Identifier: GPL-2.0-only
#include <linux/bootconfig.h>
#include <assert.h>
#include "format25/summary.h"
#include "record.h"

int main(void)
{
    unsigned char raw[MC_TOTAL], saved[MC_TOTAL], out[MC_TOTAL + 2];
    unsigned count = 0, positive = 0;
    assert(mc_separate(2, 4, 6, 13) && mc_separate(6, 13, 2, 4));
    assert(!mc_separate(1, 5, 4, 1) && !mc_separate(5, 1, 1, 6));
    assert(!mc_separate(~0ULL - 1, 2, 10, 2) && !mc_separate(1, 2, ~0ULL, 1));
    assert(!mc_separate(0, 1, 2, 4) && !mc_separate(5, 0, 8, 1));
    for (;;) {
        int expected = getchar();
        if (expected == EOF) break;
        assert(fread(raw, 1, MC_TOTAL, stdin) == MC_TOTAL);
        memcpy(saved, raw, MC_TOTAL);
        memset(out, 0x5a, sizeof(out));
        assert(mc_trial(raw, MC_TOTAL, raw, MC_TOTAL) == MC_SPAN);
        assert(mc_trial(raw, MC_TOTAL, raw + 1, MC_TOTAL) == MC_SPAN);
        assert(mc_trial(raw, MC_TOTAL-1, out, MC_TOTAL) == MC_SPAN);
        assert(mc_trial(raw, MC_TOTAL, out, MC_TOTAL-1) == MC_SPAN);
        unsigned result = mc_trial(raw, MC_TOTAL, out+1, MC_TOTAL);
        if (result != (unsigned)expected) {
            fprintf(stderr, "case %u expected %d got %u\n", count, expected, result);
            return 1;
        }
        assert(!memcmp(raw, saved, MC_TOTAL));
        assert(out[0] == 0x5a && out[MC_TOTAL+1] == 0x5a);
        if (result) {
            for (unsigned i = 1; i <= MC_TOTAL; ++i) assert(out[i] == 0x5a);
        } else {
            unsigned char target[MC_TOTAL];
            assert(fread(target, 1, MC_TOTAL, stdin) == MC_TOTAL);
            assert(!memcmp(out+1, target, MC_TOTAL));
            assert(muyu_summary((const char *)raw, MC_CFG) == 0x19a11);
            assert(muyu_summary((const char *)target, MC_CFG) == 0x19a09);
            assert(xbc_get_info(NULL, NULL) == -ENODEV);
            ++positive;
        }
        ++count;
    }
    assert(!ferror(stdin) && count > 300 && positive >= 256);
    printf("PASS %u records, %u independent XBC pairs, overlap, canaries, unchanged source\n",
           count, positive);
}
