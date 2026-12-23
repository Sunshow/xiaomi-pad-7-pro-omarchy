#!/bin/bash
# Unpack the locally cached, pinned archives inside a fresh ARM64 builder.
set -euo pipefail
test "$PWD" = /test
test ! -e /project/Platforms
test ! -e /project/Mu_Basecore
test ! -e /project/UniXNUPkg
for input in Image muyu.dtb; do test -f "$input"; done

while read -r name repo rev digest; do
    echo "$digest  /dl/$name.tar.gz" | sha256sum --check -
done <sources.lock

unpack() {
    mkdir -p "/project/$2"
    tar --no-same-owner --strip-components=1 -xzf "/dl/$1.tar.gz" -C "/project/$2"
}

unpack fw .
unpack core Mu_Basecore
unpack brotli Mu_Basecore/BaseTools/Source/C/BrotliCompress/brotli
unpack brotli Mu_Basecore/MdeModulePkg/Library/BrotliCustomDecompressLib/brotli
unpack fdt Mu_Basecore/MdePkg/Library/BaseFdtLib/libfdt
unpack onig Mu_Basecore/MdeModulePkg/Universal/RegularExpressionDxe/oniguruma
unpack mipi Mu_Basecore/MdePkg/Library/MipiSysTLib/mipisyst
unpack spdm Mu_Basecore/SecurityPkg/DeviceSecurity/SpdmLib/libspdm
unpack plus Common/Mu
unpack oem Common/Mu_OEM_Sample
unpack acpi Silicium-ACPI
unpack openssl Silicon/Silicium/OpensslPkg/Library/OpensslLib/openssl
unpack ux sources/ux
cp -R /project/sources/ux/package/UniXNUPkg /project/

source /test/env.sh
mkdir -p Conf
for name in target tools_def build_rule; do
    cp "$EDK_TOOLS_PATH/Conf/$name.template" "Conf/$name.txt"
done
make -j10 -C "$EDK_TOOLS_PATH/Source/C"
build --version
