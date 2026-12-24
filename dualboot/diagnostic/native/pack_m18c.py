# SPDX-License-Identifier: MIT
"""Package the cache experiment, preserving the exact #M18 kernel and menu."""
import hashlib
from pathlib import Path

from marker import BOOT_SIZE, FAT_START, FAT_END, read_checked, require
from pack_m18 import TRIAL as BASE, SHIM as PRIOR

SHIM = "8840a183351e464c602dc36153dd81ec5b9d39dc007ea2b3d5abfc33b1e55a56"
TRIAL = "984c1145bf45bef6ba8473e540d1fa08db0090dfddb2d32e4744aa8db6d2af9b"
ENTRY = 4096
SIZE = 25280
CALL = 0xf4
START, END = 0x2460, 0x249c


def candidate(base, stub):
    require(len(base) == BOOT_SIZE and hashlib.sha256(base).hexdigest() == BASE, "#M18")
    require(len(stub) == SIZE and hashlib.sha256(stub).hexdigest() == SHIM, "cache shim")
    old = base[ENTRY:ENTRY+SIZE]
    raw = old[:16] + bytes(8) + old[24:]
    require(hashlib.sha256(raw).hexdigest() == PRIOR and stub[16:24] == bytes(8), "base shim")
    require(raw[CALL:CALL+4] == bytes.fromhex("1f000094") and
            stub[CALL:CALL+4] == bytes.fromhex("db080094"), "FAT call")
    require(raw[START:END] == bytes(END-START) and raw[END:] == bytes(SIZE-END), "slack")
    allow = raw[:CALL] + stub[CALL:CALL+4] + raw[CALL+4:START] + stub[START:END] + raw[END:]
    require(allow == stub, "unrelated entry change")
    header = stub[:16] + old[16:24] + stub[24:]
    result = base[:ENTRY] + header + base[ENTRY+SIZE:]
    require(len(result) == BOOT_SIZE and hashlib.sha256(result).hexdigest() == TRIAL,
            "unexpected output")
    return result


def build():
    base = read_checked(Path("ram05-m18.img"), BOOT_SIZE, BASE)
    stub = read_checked(Path("MuyuBoot.bin"), SIZE, SHIM)
    out = Path("muyu-menu-ram.img")
    data = candidate(base, stub)
    with out.open("xb") as f:
        f.write(data)
    check = read_checked(out, BOOT_SIZE, TRIAL)
    require(check[FAT_START:FAT_END] == base[FAT_START:FAT_END], "changed FAT")
    require(check[:ENTRY] + base[ENTRY:ENTRY+SIZE] + check[ENTRY+SIZE:] == base,
            "inverse comparison")
    print(TRIAL, len(check), out, "same #M18 FD, FAT, kernel and DTB")


if __name__ == "__main__":
    build()
