// SPDX-License-Identifier: GPL-2.0-only
#include <linux/bootconfig.h>
#include <assert.h>
#include "summary.h"
#include "record_m28.h"
#include "view.h"
int main(void)
{
    unsigned char in[MC_TOTAL], saved[MC_TOTAL], buf[MC_TOTAL + 2], expected[MC_TOTAL];
    int good, count = 0, passed = 0;
    (void)mc_trial;
    while ((good = getchar()) != EOF) {
        struct mv_report r = {0};
        assert(fread(in, 1, sizeof(in), stdin) == sizeof(in));
        memcpy(saved, in, sizeof(in));
        assert(mv_compare(in, MC_TOTAL, in, MC_TOTAL, &r) == MV_BUFFER);
        assert(mv_compare(in, MC_TOTAL, in+1, MC_TOTAL, &r) == MV_BUFFER);
        assert(mv_compare(in, MC_TOTAL-1, buf, MC_TOTAL, &r) == MV_BUFFER);
        assert(mv_compare(in, MC_TOTAL, buf, MC_TOTAL-1, &r) == MV_BUFFER);
        memset(buf, 0x5a, sizeof(buf));
        r.status = mv_compare(in, MC_TOTAL, buf+1, MC_TOTAL, &r);
        assert(!memcmp(in, saved, sizeof(in)));
        assert(buf[0] == 0x5a && buf[MC_TOTAL+1] == 0x5a);
        assert(xbc_get_info(NULL, NULL) == -ENODEV);
        if ((r.status == MV_OK) != good) {
            fprintf(stderr, "case=%u required=%d status=%u rows=%u parent=%x child=%x tail=%u\n",
                    count, good, r.status, r.rows, r.parents, r.children, r.tail);
            return 1;
        }
        if (good) {
            assert(fread(expected, 1, sizeof(expected), stdin) == sizeof(expected));
            assert(!memcmp(buf+1, expected, MC_TOTAL));
            assert(r.original == 0x19a11 && r.candidate == 0x19a09);
            assert(r.rows >= 5 && r.rows <= 48);
            ++passed;
        } else {
            assert(!r.candidate);
            for (unsigned i = 1; i <= MC_TOTAL; ++i)
                assert(buf[i] == 0x5a);
        }
        ++count;
    }
    assert(!ferror(stdin) && count > 1000 && passed > 256 && count - passed >= 100);
    printf("PASS %d comparisons %d pairs %d refused, source and canaries intact, XBC released\n",
           count, passed, count - passed);
}
