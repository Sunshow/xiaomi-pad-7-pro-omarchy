/* SPDX-License-Identifier: MIT */
#include <assert.h>
#include <stdio.h>
#include <string.h>
#define __init
#include "record_m28.h"

static void put32(unsigned char *p, unsigned v)
{
    p[0] = v; p[1] = v >> 8; p[2] = v >> 16; p[3] = v >> 24;
}

static unsigned make_record(unsigned char *out, const char *extra)
{
    static const char base[] =
        "androidboot.hardware=qcom\n"
        "androidboot.slot_suffix=_b\n"
        "androidboot.force_normal_boot='0'\n"
        "androidboot.boot_devices=lab-bus\n"
        "androidboot.bootdevice=lab-one\n";
    unsigned sum = 0;
    size_t n = sizeof(base)-1, m = strlen(extra);
    assert(n + m <= MC_CFG);
    memset(out, '\n', MC_CFG);
    memcpy(out, base, n);
    memcpy(out+n, extra, m);
    for (unsigned i = 0; i < MC_CFG; ++i) sum += out[i];
    put32(out + MC_CFG, MC_CFG);
    put32(out + MC_CFG + 4, sum);
    memcpy(out + MC_CFG + 8, "#BOOTCONFIG\n", 12);
    return MC_TOTAL;
}

static unsigned detail_for(const char *extra)
{
    unsigned char raw[MC_TOTAL], out[MC_TOTAL];
    unsigned detail = 0;
    make_record(raw, extra);
    assert(mc_trial_detail(raw, MC_TOTAL, out, MC_TOTAL, &detail) == MC_DUPLICATE);
    return detail;
}

int main(void)
{
    unsigned char clean[MC_TOTAL], copied[MC_TOTAL];
    make_record(clean, "");
    unsigned pos = 0;
    assert(mc_trial(clean, MC_TOTAL, copied, MC_TOTAL) == MC_OK);
    assert(mc_scan(copied, MC_TOTAL, 'a', &pos) == MC_OK);
    assert(clean[pos] == 'b' && copied[pos] == 'a');
    puts("PASS existing strict-copy API remains unchanged");
    unsigned d = detail_for("androidboot.slot_suffix=_b\n");
    assert((d & 15U) == 1U && ((d >> 4) & 15U) == 1U);
    assert(((d >> 8) & 63U) == 1U && ((d >> 14) & 63U) == 5U);
    assert(((d >> 20) & 3U) == 1U);
    puts("PASS exact known duplicate -> classes 1/1 ordinals 1/5, no strings");

    d = detail_for("androidboot.bootdevice.child=x\n");
    assert((d & 15U) == 9U && ((d >> 4) & 15U) == 15U);
    assert(((d >> 8) & 63U) == 4U && ((d >> 14) & 63U) == 5U);
    assert(((d >> 20) & 3U) == 2U);
    puts("PASS parent/child conflict -> classes 9/15, relation left-parent");

    d = detail_for("androidboot.vendor_key=x\nandroidboot.vendor_key=y\n");
    assert((d & 15U) == 15U && ((d >> 4) & 15U) == 15U);
    assert(((d >> 8) & 63U) == 5U && ((d >> 14) & 63U) == 6U);
    assert(((d >> 20) & 3U) == 1U);
    puts("PASS unknown duplicate -> opaque classes and ordinals only");
    return 0;
}
