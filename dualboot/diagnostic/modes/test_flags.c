// SPDX-License-Identifier: GPL-2.0-only
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <stdlib.h>
typedef uint8_t u8;
typedef uint32_t u32;
static int rd_blank(u8 c) { return c == ' ' || c == '\t'; }
#include "flags.h"

int main(void)
{
    static const struct { const char *s; int cfg; u32 want; } rows[] = {
        {"", 0, 1},
        {"x=1 skip_initramfs recovery", 0, 0xa001},
        {"androidboot.mode=normal", 0, 0x19},
        {"androidboot.mode=charger", 0, 0x29},
        {"androidboot.mode=unknown", 0, 0x09},
        {"androidboot.mode=charger androidboot.mode=normal", 0, 0x8039},
        {"androidboot.mode = \"recovery\"\n", 1, 0x49},
        {"androidboot.mode = \"charger\"\n", 1, 0x29},
        {"androidboot.slot_suffix = \"_b\"\n", 1, 0x401},
        {"androidboot.slot_suffix=_b\nandroidboot.slot_suffix=_a\n", 1, 0x8401},
        {"console=tty0 androidboot.force_normal_boot=1 root=x", 0, 0x1007},
        {"androidboot.force_normal_boot=10", 0, 3},
        {"androidboot.force_normal_boot = \"1\"\n", 1, 7},
        {"androidboot.boot_devices=foo androidboot.bootdevice=bar", 0, 0x181},
        {"androidboot.android_dt_dir=a init=x root=abc", 0, 0x1a01},
        {"notandroidboot.mode=charger abc=\"androidboot.mode=normal abc\"", 0, 1},
        {"androidboot.mode=normal\r\nandroidboot.slot_suffix = \"_a\"\r\n", 1, 0x419},
        {"androidboot.mode=\"", 0, 0x4009},
        {"x", 1, 0x4001},
        {"= = =\n", 1, 0x4001},
    };
    for (size_t i = 0; i < sizeof(rows)/sizeof(*rows); ++i) {
        const u8 *s = (const u8 *)rows[i].s;
        unsigned n = strlen(rows[i].s);
        assert(mode_flags(s,n,rows[i].cfg) == rows[i].want);
        for (unsigned z=1; z<=n; ++z) {
            u8 *data = malloc(z);
            assert(data);
            memcpy(data,s,z);
            assert(mode_flags(data,z,rows[i].cfg) <= 0xffff);
            free(data);
        }
    }
    u32 seed = 3;
    for (u32 i = 1; i <= 32768; i *= 2) {
        u8 *p = malloc(i);
        assert(p);
        for (u32 j = 0; j < i; ++j) p[j] = (seed = seed*1664525U+1013904223U) >> 24;
        assert(mode_flags(p,i,0) <= 0xffff);
        assert(mode_flags(p,i,1) <= 0xffff);
        free(p);
    }
    printf("PASS %zu cases, all nonempty prefixes, lengths up to 32768\n",sizeof(rows)/sizeof(*rows));
}
