#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Offline tests. No hardware adapters, disk images, firmware or elevated access.
set -euo pipefail
cd "$(dirname "$0")/../.."
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
flags=(-O2 -Wall -Wextra -Werror)
cc -std=c11 "${flags[@]}" dualboot/native/simulate.c -o "$tmp/simulate"
"$tmp/simulate"
cc -std=c11 "${flags[@]}" dualboot/native/resident/test-policy.c -o "$tmp/policy"
"$tmp/policy" 1
"$tmp/policy" 2
echo 'PASS image allowlist and consistency, both generations'
cc -std=c11 "${flags[@]}" dualboot/diagnostic/shadow/test_detail.c -o "$tmp/detail"
"$tmp/detail"
c++ -std=c++20 "${flags[@]}" dualboot/diagnostic/origin/test_origin.cc -o "$tmp/origin"
"$tmp/origin"
python3 -IB dualboot/uefi/tests/fit.py dualboot/native/resident/MuyuMenu.c
python3 -B -m unittest dualboot.diagnostic.test_identify dualboot.research.test_slot_state \
  dualboot.diagnostic.test_key_notice dualboot.research.firststage.test_content \
  dualboot.research.mapping.test_return_path
python3 -B -m unittest discover -s dualboot/diagnostic/native -p test_read_m15.py
