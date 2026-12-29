#!/bin/bash
# SPDX-License-Identifier: MIT
# Compile only the isolated NVMe fixture verifier. No output for the tablet.
set -euo pipefail
umask 077
[[ "$(pwd -P)" =~ ^/tmp/m15-placement[.][a-zA-Z0-9]+/bundle-m43[.][a-zA-Z0-9]+/verified$ ]]
test -f /.dockerenv
test ! -e /dev/kmsg
test "$(wc -l < /proc/net/route)" = 1
test ! -e build-local
mkdir build-local
echo 'aa165edceae8908657a4b190e9ca902cefb38aa89448f98aac584e4e7bf505e5  libavb.sha256' |sha256sum -c -
sha256sum -c libavb.sha256 >/dev/null
test "$(wc -l < libavb.sha256)" -eq 37
# The source list is pinned, not a glob over a writable input directory.
sources=()
while read -r hash path;do
    [[ "$path" =~ ^libavb/(sha/)?[a-z0-9_]+[.][ch]$ ]]
    if [[ "$path" == *.c ]];then sources+=("$path");fi
done < libavb.sha256
objects=()
for c in "${sources[@]}";do
    o=build-local/"$(basename "$c" .c)".o
    test ! -e "$o"
    gcc -O2 -DAVB_COMPILATION -DAVB_ENABLE_DEBUG -Ilibavb -Ilibavb/sha -c "$c" -o "$o"
    objects+=("$o")
done
ar rcs build-local/libavb.a "${objects[@]}"
common=(-std=gnu11 -Wall -Wextra -Werror -I. -Ilibavb/sha verify.c build-local/libavb.a -lcrypto)
gcc -O2 "${common[@]}" -o build-local/verify
gcc -O1 -g -fsanitize=address,undefined -fno-sanitize-recover=all -fno-omit-frame-pointer \
    "${common[@]}" -o build-local/verify-san
gcc -O2 -DVIRTUAL_SOC_BUS "${common[@]}" -o build-local/verify-bus
sha256sum build-local/{libavb.a,verify,verify-san,verify-bus}
