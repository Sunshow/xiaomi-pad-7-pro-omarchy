"""Build the #M14 diagnostic from the exact RAM / 05 and #11 inputs."""
# SPDX-License-Identifier: MIT
from pathlib import Path
import hashlib
from marker import (BOOT_SIZE, IMAGE_OFFSET, IMAGE_SIZE, PRODUCTION, RAM05,
                    read_checked, require)

M14 = "a951f4f3229d543dae54c26b7d667d626275e3f88ed9eba2475884c2f5c617e2"
TRIAL = "d219a87afe9c472d0cc213928fb4285778073dae9d203f4c3eb8dfb1d78ed889"


def build():
    old = read_checked(Path("original.img"), BOOT_SIZE, RAM05)
    stock = read_checked(Path("production"), IMAGE_SIZE, PRODUCTION)
    diagnostic = read_checked(Path("Image"), IMAGE_SIZE, M14)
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
