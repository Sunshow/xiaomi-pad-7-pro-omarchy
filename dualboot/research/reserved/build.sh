#!/bin/bash
# SPDX-License-Identifier: MIT
# In a fresh, private guard31 lab with the audited M30 data and DT templates.
set -euo pipefail
umask 077
test -f /.dockerenv
[[ "$PWD" = /tmp/*/guard31 ]]
test ! -e check
test -z "$(ls -A menu)"
f=/project/Mu_Basecore/MdePkg/Library/BaseFdtLib/libfdt/libfdt
echo "dd7c00cd8c23638a934b20f902ac94dbd75c752455549f55b6a7baf30d51daea  $f/fdt_rw.c" | sha256sum -c -
sha256sum -c - <<'SUM'
1cac2fab041a2b8c7f5f7ff7d3a1744b3e858e3a3b6c49352929c3d180dfab85  dt-lib/compile.sh
3c56dd6ac4cad1a06c61f2170425e732b20dbef086739899a5dcf2b6f9802433  dt-lib/detach.c
6e62fb1a5ef73b99d8e68ced619d325eda0fe3e66074afb28605380571a47f5a  dt-lib/retarget.c
56c578764e932a81a2adc07442ddbf41fb7bd11685dcf79c1221325008ae2bd3  dt-lib/runtime.c
e787c0716cd38a1a7a0f2e46d0c9e6266a55c60e39ffaf5a8021d220821496e5  dt-lib/minimal/extra.c
208ca751a2ceb8d8dca9531b07d983b869d67ba016c5f61279afd4d263cccff6  dt-lib/minimal/stdlib.h
29173be0dc509c70d2b7874a4da5605d8c0e79a8533f02610974d7b5bb9c2936  dt-lib/minimal/string.h
d7251cb513a68474dfc0a2d32d915a0132dee17b279d56b73fedbb9a0f35e8f5  references.py
e7d042b4c814341b4305e926f2e65e862283c59064e46eb199844fde747d4172  /usr/lib/aarch64-linux-gnu/libfdt.so
SUM
(cd dt-lib && bash compile.sh)
clang --target=aarch64-windows-msvc -Oz -Wall -Wextra -Werror -ffreestanding -fno-builtin \
  -fno-stack-protector -ffunction-sections -fdata-sections -Idt-lib/minimal -I"$f" \
  -c zero.c protect.c "$f/fdt_rw.c"
gcc -std=c11 -D_GNU_SOURCE -fno-omit-frame-pointer -fsanitize=address,undefined \
  -fno-sanitize-recover=all -g -O1 -Wall -Wextra -Werror \
  check.c protect.c dt-lib/{detach,retarget}.c -lfdt -o check
python3 -Bu fixtures.py
