#!/bin/bash
# SPDX-License-Identifier: MIT
set -euo pipefail
test -f /.dockerenv && [[ "$PWD" = /tmp/*/bundle-m37.*/dual ]] || exit 1
test ! -e project/Build
python3 -IB menu37.py
python3 -IB fit.py project/UniXNUPkg/Library/UniXNULib/MuyuMenu.c
sed "s|/project|$PWD/project|g" env.sh > lab-env.sh
(
  source lab-env.sh
  test "$WORKSPACE" = "$PWD"
  export SOURCE_DATE_EPOCH=1797984000
  build -n 6 -p Platforms/Xiaomi/muyuPkg/muyu.dsc -a AARCH64 -b RELEASE -t CLANGPDB \
    -D BUILDID_STRING=muyu -D MEMORY_PROTECTION=TRUE -D SHIP_MODE=FALSE -D ENABLE_SECUREBOOT=0 \
    -D FD_BASE=0xB0100000 -D FD_SIZE=0x300000 -D FD_BLOCKS=0x300
  out=Build/muyuPkg/RELEASE_CLANGPDB
  cp "$out/FV/SILICIUM_UEFI.fd" "$out/AARCH64/UniXNU.efi" "$out/FV/Guid.xref" ../
) > build.log 2>&1 || { tail -40 build.log; exit 1; }
tail -4 build.log
sed 's|Path("/project/Build/|Path("project/Build/|' ../lab/pack.py > volume37.py
python3 -B -c 'import volume37;volume37.verify_volume()'
sha256sum SILICIUM_UEFI.fd UniXNU.efi
