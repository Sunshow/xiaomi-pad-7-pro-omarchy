#!/bin/bash
# SPDX-License-Identifier: MIT
set -euo pipefail
cd /test
f=/project/Mu_Basecore/MdePkg/Library/BaseFdtLib/libfdt/libfdt
clang --target=aarch64-linux-gnu -c MuyuBoot.S -o MuyuBoot.o
clang -Os -std=gnu11 -Wall -Wextra -Werror -ffreestanding -fno-builtin -fno-stack-protector \
  -fno-unwind-tables -fno-asynchronous-unwind-tables -fno-pic -fno-pie -mcmodel=tiny \
  -mgeneral-regs-only -mstrict-align -ffunction-sections -fdata-sections -fstack-usage \
  -I"$f" -c inspect.c runtime.c "$f"/{fdt,fdt_ro,fdt_check}.c
ld.lld -static -nostdlib --gc-sections -T shim.ld -o shim.elf MuyuBoot.o inspect.o runtime.o fdt.o fdt_ro.o fdt_check.o
llvm-readelf -S -r shim.elf
llvm-objcopy -O binary --only-section=.stub shim.elf MuyuBoot.bin
wc -c MuyuBoot.bin
awk -F '\t' '$2 > max {max=$2; line=$0} END {print "max frame",line; if(max>1024) exit 1}' *.su
llvm-nm -n shim.elf | grep -E ' start$| payload$| diagnose$'
