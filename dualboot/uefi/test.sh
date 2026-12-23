#!/bin/bash
# Inside the offline builder, after pack.py. No USB pass-through is required.
set -euo pipefail
test "$PWD" = /test
gcc -O2 -Wall -Werror -I/project/Platforms/Xiaomi/shengPkg/Drivers/ShengKeyInputDxe tests/keys.c -o keys
./keys
python3 -u verify_stub.py
for scenario in timer keys missing linux; do
    python3 -u qemu.py "$scenario"
done
