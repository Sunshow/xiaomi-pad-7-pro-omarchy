// SPDX-License-Identifier: GPL-2.0-only
#include <linux/bootconfig.h>
#include <assert.h>
#include "summary.h"

int main(int argc, char **argv)
{
    (void)argv;
    if (argc == 2) {
        char data[866];
        size_t n = fread(data, 1, sizeof(data), stdin);
        assert(n == 865);
        printf("%05x\n", muyu_summary(data, n));
        return 0;
    }
    static const struct { const char *body; unsigned int expected; } tests[] = {
        {"", 0},
        {"x=1\n", 0x18000},
        {"androidboot.force_normal_boot=1\n", 0x18002},
        {"androidboot.force_normal_boot=0\n", 0x18001},
        {"androidboot.force_normal_boot='1'\n", 0x18002},
        {"androidboot.force_normal_boot=10\n", 0x18004},
        {"androidboot.force_normal_boot=1,0\n", 0x18005},
        {"androidboot.force_normal_boot\n", 0x18005},
        {"androidboot.slot_suffix=_b\n", 0x18010},
        {"androidboot.slot_suffix=_a\n", 0x18008},
        {"androidboot.slot_suffix=_a\nandroidboot.slot_suffix=_b\n", 0x10000},
        {"androidboot.slot_suffix=_a,_b\n", 0x18028},
        {"androidboot.mode=charger\n", 0x18080},
        {"androidboot.mode=normal\n", 0x18040},
        {"androidboot.mode=recovery\n", 0x180c0},
        {"androidboot.mode='broken\n", 0x10000},
        {"androidboot.boot_devices=a\nandroidboot.bootdevice=b\n", 0x18a00},
        {"androidboot.boot_device=a\nandroidboot.bootdevice=b\n", 0x18c00},
        {"androidboot { hardware = qcom; fstab_suffix = qcom; }\n", 0x1b000},
        {"kernel.root=never-applied\n", 0x1c000},
        {"init.test=never-applied\n", 0x1c000},
    };
    assert(!muyu_summary(NULL, 80));
    assert(!muyu_summary("x", 866));
    for (unsigned int i=0; i<sizeof(tests)/sizeof(tests[0]); ++i) {
        unsigned int r=muyu_summary(tests[i].body,strlen(tests[i].body));
        if (r != tests[i].expected) {
            fprintf(stderr,"wrong result at row %u: %x\n",i,r);
            return 1;
        }
        assert(xbc_get_info(NULL, NULL) == -ENODEV);
    }
    printf("PASS %zu XBC summaries, null and over-limit, parser released\n",
           sizeof(tests)/sizeof(tests[0]));
    return 0;
}
