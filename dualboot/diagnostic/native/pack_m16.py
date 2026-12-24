"""Build the #M16 diagnostic from the exact RAM / 05 and #11 inputs."""
# SPDX-License-Identifier: MIT
from pathlib import Path
import hashlib
from marker import (BOOT_SIZE, IMAGE_OFFSET, IMAGE_SIZE, PRODUCTION, RAM05,
                    read_checked, require)

M16 = "ec825893336437524bb0057dc76a426eefb6bdd4bca266a0df71ab3e305d09e5"
TRIAL = "9e964fac79c3f41f48d75636462a8c8f4a65a404b19fa1383638bc32ae5edcd4"


def build():
    old = read_checked(Path("original.img"), BOOT_SIZE, RAM05)
    stock = read_checked(Path("production"), IMAGE_SIZE, PRODUCTION)
    diagnostic = read_checked(Path("Image"), IMAGE_SIZE, M16)
    require(old.count(stock) == 1 and old.index(stock) == IMAGE_OFFSET, "stock kernel")
    require(diagnostic[0x3ffb88:0x3ffba0].hex() ==
            "e303002a620f40f95f0016eb200c00545f0019eb80020054", "sysctl window")
    require(diagnostic[0x403918:0x403930].hex() ==
            "c0035fd63f2303d5fd7bbea9fd030091f35301a9f30301aa", "kernfs window")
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
