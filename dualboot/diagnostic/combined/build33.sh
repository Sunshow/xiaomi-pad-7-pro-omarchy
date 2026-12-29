#!/bin/bash
# SPDX-License-Identifier: MIT
# Build data inspection functions only. No VM test program or entrypoint.
set -euo pipefail
test -f /.dockerenv
[[ "$PWD" = /tmp/*/bundle-m33.*/lab ]]
f=/project/Mu_Basecore/MdePkg/Library/BaseFdtLib/libfdt/libfdt
sha256sum -c - <<'SUM'
a9706eedef80910751e1d7190ccfe4fc37c19da10816a4778c3330cc26195c87  layout32.inc
165da87567223086788ebf5a4c8c0b61f65e9a18c98c013cd13827f5404b7101  zero.c
3c56dd6ac4cad1a06c61f2170425e732b20dbef086739899a5dcf2b6f9802433  dt-lib/detach.c
6e62fb1a5ef73b99d8e68ced619d325eda0fe3e66074afb28605380571a47f5a  dt-lib/retarget.c
1cac2fab041a2b8c7f5f7ff7d3a1744b3e858e3a3b6c49352929c3d180dfab85  dt-lib/compile.sh
SUM
echo "dd7c00cd8c23638a934b20f902ac94dbd75c752455549f55b6a7baf30d51daea  $f/fdt_rw.c" | sha256sum -c -
(cd dt-lib && bash compile.sh)
clang --target=aarch64-windows-msvc -Oz -Wall -Wextra -Werror -ffreestanding -fno-builtin \
    -fno-stack-protector -ffunction-sections -fdata-sections -Idt-lib/minimal -I"$f" \
    -c combined33.c zero.c "$f/fdt_rw.c"
sha256sum *.o
