"""Build the #M11 diagnostic from the exact RAM / 05 and #11 inputs."""
# SPDX-License-Identifier: MIT
from pathlib import Path
import hashlib
from marker import (BOOT_SIZE, IMAGE_OFFSET, IMAGE_SIZE, PRODUCTION, RAM05,
                    read_checked, require)

M11 = "773b7b03c24bddf7d2d036bee23b0326567bf456218aa9c449e45ce7203c981e"
TRIAL = "1d6b91b81b247bca9787ca570da0faed0305031e69a0f5ac87e0e05740b142f1"


def build():
    old = read_checked(Path("original.img"), BOOT_SIZE, RAM05)
    stock = read_checked(Path("production"), IMAGE_SIZE, PRODUCTION)
    diagnostic = read_checked(Path("Image"), IMAGE_SIZE, M11)
    require(old.count(stock) == 1 and old.index(stock) == IMAGE_OFFSET, "stock kernel")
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
