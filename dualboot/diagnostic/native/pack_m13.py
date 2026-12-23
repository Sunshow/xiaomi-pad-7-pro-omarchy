"""Build the #M13 diagnostic from the exact RAM / 05 and #11 inputs."""
# SPDX-License-Identifier: MIT
from pathlib import Path
import hashlib
from marker import (BOOT_SIZE, IMAGE_OFFSET, IMAGE_SIZE, PRODUCTION, RAM05,
                    read_checked, require)

M13 = "4debe25a356f74caf8ae0f0580f2c331286c6cd1dd84c617299f749c5b8ba704"
TRIAL = "6ec24dfe48d8cd7dafe8f3fe58e21de8bfaad3ca69a0bf09071e63a89980b731"


def build():
    old = read_checked(Path("original.img"), BOOT_SIZE, RAM05)
    stock = read_checked(Path("production"), IMAGE_SIZE, PRODUCTION)
    diagnostic = read_checked(Path("Image"), IMAGE_SIZE, M13)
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
