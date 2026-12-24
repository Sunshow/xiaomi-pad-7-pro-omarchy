# SPDX-License-Identifier: MIT
"""Build #M18 only from the reviewed first-stage reader and linked ARM64 Image."""
from pathlib import Path
import hashlib
from marker import (BOOT_SIZE, IMAGE_OFFSET, IMAGE_SIZE, PRODUCTION, RAM05,
                    read_checked, require)
from span_m17 import verify

M18 = "f56f26a9de3a18852b73a5cdc47616d03b6ac01b3dd346e8e2dec1ca12abd396"
TRIAL = "2520d6d9e11fd89a12125fbef5fe515f5be03b063b28b967c478b9627c6d7f73"
ORIGINAL_SHIM = "1c5570b88ef8b5678d4af58ebf9669ff449d7529c9cbd0d82a38162c404b4797"
SHIM = "393d2a039c4d5a9eba2478bc24c83ae77451e2894b5fc66e1a7f671366706686"


def build():
    old = read_checked(Path("original.img"), BOOT_SIZE, RAM05)
    stock = read_checked(Path("production"), IMAGE_SIZE, PRODUCTION)
    new = read_checked(Path("Image"), IMAGE_SIZE, M18)
    symbols = read_checked(Path("System.map"), 6165927,
                           "1f35b1a6c115114cba6526d597f50fb599f4edac26eb2a8f980161ad7d51aa3a")
    verify(new, symbols.decode("ascii"), "m18")
    require(old.count(stock) == 1 and old.index(stock) == IMAGE_OFFSET, "stock kernel")
    stub = read_checked(Path("MuyuBoot.bin"), 25280, SHIM)
    prior = old[4096:4096 + len(stub)]
    require(hashlib.sha256(prior[:16] + bytes(8) + prior[24:]).hexdigest() == ORIGINAL_SHIM and
            stub[16:24] == bytes(8), "original entry")
    header = stub[:16] + prior[16:24] + stub[24:]
    result = old[:4096] + header + old[4096 + len(stub):].replace(stock, new)
    require(hashlib.sha256(result).hexdigest() == TRIAL, "diagnostic digest")
    out = Path("muyu-menu-ram.img")
    with out.open("xb") as f:
        f.write(result)
    verified = read_checked(out, BOOT_SIZE, TRIAL)
    require(verified.replace(header, prior).replace(new, stock) == old, "inverse comparison")
    print(TRIAL, len(result), out)


if __name__ == "__main__":
    build()
