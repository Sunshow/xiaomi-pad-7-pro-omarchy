#!/bin/bash
# SPDX-License-Identifier: MIT
set -euo pipefail
cd /test
python3 -IB shim_m20.py
f=/project/Mu_Basecore/MdePkg/Library/BaseFdtLib/libfdt/libfdt
clang --target=aarch64-linux-gnu -c Entry20.S -o Entry20.o
clang -Os -std=gnu11 -Wall -Wextra -Werror -ffreestanding -fno-builtin -fno-stack-protector \
  -fno-unwind-tables -fno-asynchronous-unwind-tables -fno-pic -fno-pie -mcmodel=tiny \
  -mgeneral-regs-only -mstrict-align -ffunction-sections -fdata-sections -fstack-usage \
  -I"$f" -c layout.c runtime.c "$f"/{fdt,fdt_ro,fdt_check}.c
ld.lld -static -nostdlib --gc-sections -T layout.ld -o layout.elf Entry20.o layout.o runtime.o fdt.o fdt_ro.o fdt_check.o
llvm-readelf -S -r layout.elf
llvm-objcopy -O binary --only-section=.stub layout.elf Entry20.bin
wc -c Entry20.bin
awk -F '\t' '$2 > max {max=$2; line=$0} END {print "max frame",line; if(max>1024) exit 1}' *.su
llvm-nm -n layout.elf | grep -E ' start$| payload$| probe$'
