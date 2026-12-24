// SPDX-License-Identifier: GPL-2.0-only
// Reuse both shipped observers on fixed-length synthetic data.
#include <stdint.h>
#include <stdio.h>
typedef uint8_t u8;
typedef uint32_t u32;
typedef uint64_t u64;
#include "measure.h"
#include "parts.h"
#include "flags.h"

int main(void)
{
    u8 cmd[1436], cfg[865];
    const char slot[] = "androidboot.slot_suffix";
    const char force[] = "androidboot.force_normal_boot";

    (void)rd_check;
    (void)muyu_valid_pair;
    if (fread(cmd, 1, sizeof(cmd), stdin) != sizeof(cmd) ||
        fread(cfg, 1, sizeof(cfg), stdin) != sizeof(cfg) || getchar() != EOF)
        return 1;
    printf("%04x %04x %u %u\n", mode_flags(cmd, sizeof(cmd), 0),
           mode_flags(cfg, sizeof(cfg), 1),
           rd_single(cfg, sizeof(cfg), slot, sizeof(slot) - 1, "_b", 2),
           rd_single(cfg, sizeof(cfg), force, sizeof(force) - 1, "1", 1));
    return 0;
}
