// SPDX-License-Identifier: GPL-2.0-only
/* Host-side comparison of the exact #M28 field scanner and Linux XBC. */
#include <linux/bootconfig.h>
#include <assert.h>
#include <stdint.h>
typedef uint8_t u8;
typedef uint32_t u32;
typedef uint64_t u64;
#include "measure.h"
#include "parts.h"
#include "flags.h"
#include "summary.h"
#include "record_m28.h"

int main(void)
{
    unsigned char p[MC_TOTAL], q[MC_TOTAL];
    const char slot[] = "androidboot.slot_suffix";
    unsigned detail = 0;
    (void)mc_trial;
    (void)rd_check;
    (void)muyu_valid_pair;
    assert(fread(p, 1, sizeof(p), stdin) == sizeof(p) && getchar() == EOF);
    unsigned code = mc_trial_detail(p, sizeof(p), q, sizeof(q), &detail);
    unsigned xbc = muyu_summary((const char *)p, MC_CFG);
    unsigned pair = (!code && xbc == 0x19a11) ? muyu_summary((const char *)q, MC_CFG) : 0;
    assert(xbc_get_info(NULL, NULL) == -ENODEV);
    printf("%04x %u %05x %02x %06x %05x\n", mode_flags(p, MC_CFG, 1),
           rd_single(p, MC_CFG, slot, sizeof(slot)-1, "_b", 2), xbc, code, detail, pair);
    return 0;
}
