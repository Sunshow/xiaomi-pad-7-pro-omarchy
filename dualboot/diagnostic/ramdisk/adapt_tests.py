# SPDX-License-Identifier: MIT
"""Prepare the two QEMU tests in an empty copy of the #M21 lab."""
from hashlib import sha256
from pathlib import Path


def read(name, pin):
    data = Path(name).read_bytes()
    if sha256(data).hexdigest() != pin:
        raise ValueError(name)
    return data.decode()


s = read("entry_m21.py", "525381b67ef9bf12f506000b39996a0c1b5411c9467325b9f09b2dae8c347824")
s = s.replace("from pack_m21 import candidate, checked, TRIAL, SIZE, EMPTY, REPORT, N, FAT",
              "from pack_m21 import N\nfrom pack_m22 import candidate, checked, TRIAL, SIZE, EMPTY, REPORT, FAT")
s = s.replace("ram04-m21.img", "ram04-m22.img").replace(
    '"ram04-m20.img", "Entry21.bin", "SILICIUM_UEFI.fd", "Image"', '"ram04-m21.img", "Image"')
s = s.replace("range(4):\n        mutated", "range(2):\n        mutated").replace(
    "PASS 4 damaged", "PASS 2 damaged")
with Path("entry_m22.py").open("x") as f:
    f.write(s)
s = read("handoff_m21.py", "0e4eb7a56d656ac4058f75679d508857912a3c3bb949ff63d73e182f8ce7a2f0")
s = s.replace("pack_m21", "pack_m22").replace("ram04-m21.img", "ram04-m22.img").replace("M21", "M22")
# Synthetic payload has a valid trailer and one B suffix, no vendor data.
s = s.replace('require(check == expected_check, "post-EFI CRC comparison")', '''parts = 17 if expected_check == 0x2103 else 0
            require(check == (expected_check | parts << 16), "post-EFI CRC and parts")
            check &= 0xffff''')
s = s.replace("    for msg in expected:", '''    expected += [f"M22 parts trailer={parts & 1} vendor=0 stock=0 prefix=0 slotB={parts >> 4} normal=0 exact=0"]
    for msg in expected:''')
with Path("handoff_m22.py").open("x") as f:
    f.write(s)
