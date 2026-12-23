#!/bin/bash
# SPDX-License-Identifier: MIT
# Build a raw QEMU test fixture in an isolated copy of this directory.
set -euo pipefail
f=/project/Mu_Basecore/MdePkg/Library/BaseFdtLib/libfdt/libfdt
clang --target=aarch64-linux-gnu -c start.S -o start.o
clang -Os -std=gnu11 -Wall -Wextra -Werror -ffreestanding -fno-builtin -fno-stack-protector \
  -fno-unwind-tables -fno-asynchronous-unwind-tables -fno-pic -fno-pie -mcmodel=tiny \
  -mgeneral-regs-only -mstrict-align -ffunction-sections -fdata-sections -fstack-usage \
  -I"$f" -I../diagnostic -c stage.c ../diagnostic/runtime.c "$f"/{fdt,fdt_ro,fdt_check}.c
ld.lld -static -nostdlib --gc-sections -T ../diagnostic/shim.ld -o fixture.elf \
  start.o stage.o runtime.o fdt.o fdt_ro.o fdt_check.o
llvm-objcopy -O binary --only-section=.stub fixture.elf fixture.bin
llvm-nm -n fixture.elf | grep -E ' start$| payload$| stage$| rejected$'
awk -F '\t' '$2 > 1024 {print; exit 1}' *.su
sha256sum fixture.bin
