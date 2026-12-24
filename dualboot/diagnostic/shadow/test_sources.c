// SPDX-License-Identifier: GPL-2.0-only
// Host-only test. Require four pinned static board trees. Edit scratch only.
#include <assert.h>
#include <limits.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <libfdt.h>

typedef uint32_t u32;
typedef uint8_t u8;
static int rd_eq(const u8 *p, const char *s, u32 n)
{
    return memcmp(p, s, n) == 0;
}
#include "sources.h"

int main(int argc, char **argv)
{
    const char *keys[] = {"slot_suffix","slot","mode","force_normal_boot","android_dt_dir",
                          "fstab_suffix","hardware","bootdevice","boot_devices","boot_device",
                          "super_partition"};
    const char *fields[] = {"androidboot.slot_suffix=_b", "androidboot.mode=charger",
                            "androidboot.force_normal_boot=0", "androidboot.android_dt_dir=/test",
                            "androidboot.fstab_suffix=other", "androidboot.hardware=qcom",
                            "androidboot.bootdevice=lab", "androidboot.boot_devices=lab",
                            "androidboot.super_partition=super", "androidboot.recovery=1",
                            "skip_initramfs", "rdinit=/init", "bootconfig=1"};
    assert(argc == 5);
    for (int i = 1; i < argc; ++i) {
        size_t cap = 2 << 20;
        void *src = malloc(cap), *tmp = malloc(cap);
        assert(src && tmp);
        FILE *fp = fopen(argv[i], "rb");
        assert(fp);
        size_t n = fread(src, 1, cap, fp);
        assert(n && n < cap && !ferror(fp) && !fclose(fp));
        assert(!fdt_check_full(src, n) && n == fdt_totalsize(src));
        int count;
        const u8 *cmd = fdt_getprop(src, fdt_path_offset(src, "/chosen"), "bootargs", &count);
        assert(cmd && count == 685 && !cmd[count-1]);
        u32 tree = muyu_tree_sources(src), line = muyu_cmd_sources(cmd, count-1);
        printf("static %d tree=%04x line=%04x bytes=%d\n", i-1, tree, line, count);
        assert(tree == 1 && line == 1);
        assert(!fdt_open_into(src, tmp, cap));
        int fw = fdt_path_offset(tmp, "/firmware");
        if (fw == -FDT_ERR_NOTFOUND) fw = fdt_add_subnode(tmp, 0, "firmware");
        assert(fw >= 0);
        int android = fdt_add_subnode(tmp, fw, "android");
        assert(android >= 0 && muyu_tree_sources(tmp) == 3);
        assert(!fdt_setprop_string(tmp, android, "compatible", "android,firmware"));
        assert(muyu_tree_sources(tmp) == 7);
        assert(fdt_add_subnode(tmp, android, "fstab") >= 0 && muyu_tree_sources(tmp) == 15);
        for (unsigned j = 0; j < sizeof(keys)/sizeof(*keys); ++j) {
            assert(!fdt_setprop_string(tmp, android, keys[j], "_b"));
            assert(muyu_tree_sources(tmp) == (15u | (16u << j)));
            assert(!fdt_delprop(tmp, android, keys[j]));
        }
        assert(muyu_tree_sources(src) == 1 && muyu_tree_sources(tmp) == 15);
        free(src);
        free(tmp);
    }
    for (unsigned j = 0; j < sizeof(fields)/sizeof(*fields); ++j) {
        const u8 *s = (const u8 *)fields[j];
        assert(muyu_cmd_sources(s, strlen(fields[j])) == (1u | (2u << j)));
    }
    assert(muyu_cmd_sources((const u8 *)"x\0y", 3) == 0x8001);
    puts("PASS 4 static trees, 56 DT mutations, 13 command fields and embedded NUL");
}
