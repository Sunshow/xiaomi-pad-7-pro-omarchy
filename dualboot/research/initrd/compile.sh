#!/bin/bash
# SPDX-License-Identifier: MIT
set -euo pipefail
test -f /.dockerenv
test "$(basename "$PWD")" = dt-lib
f=/project/Mu_Basecore/MdePkg/Library/BaseFdtLib/libfdt/libfdt
(cd "$f";sha256sum -c - <<'SUM'
3cbcd38b08f16025a81086dbf24fb920fb752435dcb9d852595d407b1d09dd9e  fdt.c
92d69094f58e3f11c111b821375b854fe8a8e68fec36c8dd0f3f0ac6980649a9  fdt_ro.c
a26966b2d991b432473f5c7f6740a3db97ae51313da0ad9eba56048d56c06c73  fdt_wip.c
17475451c6fece9b27097b3a3709540299e2316ca33a1c37605b97230ff31c7e  fdt_check.c
60269146c0f49a3da5e260763f4c59ff3257bc1ca01d0b11784ded6d2cb07492  fdt.h
4667c976a8fab4c881dabcb0a279a3b1666e6d9b72e4a838bdf705a81e390d02  libfdt.h
273bb264cacd60bb005cfa558bee084558469b9107eaf40d7e1362571ed1bc94  libfdt_env.h
7c29a6e30115cdd0a30fb4014c7674ead0d4bd39b9989bed46acb4f838bbd4e8  libfdt_internal.h
SUM
)
clang --target=aarch64-windows-msvc -Oz -Wall -Wextra -Werror -ffreestanding -fno-builtin \
    -fno-stack-protector -ffunction-sections -fdata-sections -Iminimal -I"$f" \
    -c detach.c retarget.c runtime.c minimal/extra.c "$f"/{fdt,fdt_ro,fdt_check,fdt_wip}.c
sha256sum detach.o retarget.o fdt.o fdt_check.o fdt_ro.o fdt_wip.o runtime.o extra.o
