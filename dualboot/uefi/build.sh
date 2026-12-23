#!/bin/bash
# Run inside the disposable ARM64 builder after preparing the Mu workspace.
set -euo pipefail
test "${WORKSPACE:-}" = /project
test "$PWD" = /test
export SOURCE_DATE_EPOCH=1797984000
python3 art.py
python3 integrate.py
cd "$WORKSPACE"
build -n 12 -p Platforms/Xiaomi/muyuPkg/muyu.dsc -a AARCH64 -b RELEASE -t CLANGPDB -D BUILDID_STRING=muyu -D MEMORY_PROTECTION=TRUE -D SHIP_MODE=FALSE -D ENABLE_SECUREBOOT=0 -D FD_BASE=0xB0100000 -D FD_SIZE=0x300000 -D FD_BLOCKS=0x300
out=Build/muyuPkg/RELEASE_CLANGPDB
cp "$out/FV/SILICIUM_UEFI.fd" "$out/AARCH64/UniXNU.efi" "$out/FV/Guid.xref" /test/
cd /test
clang --target=aarch64-linux-gnu -c MuyuBoot.S -o MuyuBoot.o
llvm-objcopy -O binary --only-section=.text MuyuBoot.o MuyuBoot.bin
sha256sum MuyuBoot.bin SILICIUM_UEFI.fd UniXNU.efi
