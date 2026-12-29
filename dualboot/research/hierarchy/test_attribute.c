// SPDX-License-Identifier: GPL-2.0-only
#include <linux/bootconfig.h>
#include <assert.h>
#include "summary.h"
#include "record_m28.h"
#include "probe30.h"

int main(void)
{
    unsigned char src[MC_TOTAL], before[MC_TOTAL], out[MC_TOTAL + 2];
    (void)mc_trial;
    while (fread(src, 1, sizeof(src), stdin) == sizeof(src)) {
        struct mx_result x = { .status = 0xff };
        struct mv_report r = { .status = 0xff };
        struct mv_report sandbox = { .status = 0xff, .sandbox = 1 };
        memcpy(before, src, sizeof(src));
        memset(out, 0x5a, sizeof(out));
        r.status = mv_compare(src, MC_TOTAL, out+1, MC_TOTAL, &r);
        assert(out[0] == 0x5a && out[MC_TOTAL+1] == 0x5a);
        memset(out+1, 0, MC_TOTAL);
        mx_survey(src, &x);
        if (r.status == MV_SOURCE && !x.status && x.matched && !x.arrays &&
            !(x.nested & ~(1U << 8)) && !(x.seen & ~(0x706U | x.matched)))
            sandbox.status = mv_compare(src, MC_TOTAL, out+1, MC_TOTAL, &sandbox);
        if (!sandbox.status) {
            unsigned diff = 0;
            for (unsigned i = 0; i < MC_CFG; i++) {
                if (src[i] == out[1+i]) continue;
                assert(src[i] == 'b' && out[1+i] == 'a');
                ++diff;
            }
            assert(diff == 1 && mc_sum(src) == mc_sum(out+1)+1);
            assert(sandbox.original == 0x19a11 && sandbox.candidate == 0x19a09);
        }
        assert(!memcmp(before, src, MC_TOTAL) && out[0] == 0x5a && out[MC_TOTAL+1] == 0x5a);
        assert(xbc_get_info(NULL, NULL) == -ENODEV);
        printf("%02x %u %04x %04x %04x %04x %02x %016llx %02x %05x/%05x %02x %05x/%05x\n",
               x.status, x.rows, x.seen, x.nested, x.matched, x.arrays, x.alias, x.kinds,
               sandbox.status, sandbox.original, sandbox.candidate, r.status, r.original, r.candidate);
    }
    assert(feof(stdin) && !ferror(stdin));
}
