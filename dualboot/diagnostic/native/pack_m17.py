"""Build the #M17 diagnostic from the exact RAM / 05 and #11 inputs."""
# SPDX-License-Identifier: MIT
from pathlib import Path
import hashlib
from marker import (BOOT_SIZE, IMAGE_OFFSET, IMAGE_SIZE, PRODUCTION, RAM05,
                    read_checked, require)
from span_m17 import verify

M17 = "7c91dbf5963bcb3555dcaa7f111824aa7404a3dcc9835e9b28e9f660d2d84bd9"
TRIAL = "eb909d638f1ec251ae0e8a0c10d8a93bf2ceceeedef97ddcf99ba4464ac706ee"


def build():
    old = read_checked(Path("original.img"), BOOT_SIZE, RAM05)
    stock = read_checked(Path("production"), IMAGE_SIZE, PRODUCTION)
    diagnostic = read_checked(Path("Image"), IMAGE_SIZE, M17)
    require(old.count(stock) == 1 and old.index(stock) == IMAGE_OFFSET, "stock kernel")
    symbols = read_checked(Path("System.map"), 6165891,
                           "2d2b7d2507b5cf4f53261530767d94d25108f6c62c87c9559dbff759f2783cf0")
    verify(diagnostic, symbols.decode("ascii"))
    result = old.replace(stock, diagnostic)
    require(hashlib.sha256(result).hexdigest() == TRIAL, "diagnostic digest")
    out = Path("muyu-menu-ram.img")
    with out.open("xb") as f:
        f.write(result)
    verified = read_checked(out, BOOT_SIZE, TRIAL)
    require(verified.replace(diagnostic, stock) == old, "inverse comparison")
    print(TRIAL, len(result), out)


if __name__ == "__main__":
    build()
