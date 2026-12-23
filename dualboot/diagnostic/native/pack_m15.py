"""Build the #M15 diagnostic from the exact RAM / 05 and #11 inputs."""
# SPDX-License-Identifier: MIT
from pathlib import Path
import hashlib
from marker import (BOOT_SIZE, IMAGE_OFFSET, IMAGE_SIZE, PRODUCTION, RAM05,
                    read_checked, require)

M15 = "e8efa66f95fa5915ed8afa80e98451b47fe79e919c2798510b70bf2ebb2603b8"
TRIAL = "1ff13c660ee6b228a66817b39455108d63d8da24a51ee5c810a48ba553c07fb7"


def build():
    old = read_checked(Path("original.img"), BOOT_SIZE, RAM05)
    stock = read_checked(Path("production"), IMAGE_SIZE, PRODUCTION)
    diagnostic = read_checked(Path("Image"), IMAGE_SIZE, M15)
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
