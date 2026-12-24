# SPDX-License-Identifier: MIT
"""Build the read-only QEMU check. Uses the same subset of libfdt as RAM / 05."""
from pathlib import Path
from prepare import PINS, check
import subprocess

root = Path("/project/Mu_Basecore/MdePkg/Library/BaseFdtLib/libfdt/libfdt")
LIB = {
    "fdt.c": "3cbcd38b08f16025a81086dbf24fb920fb752435dcb9d852595d407b1d09dd9e",
    "fdt_ro.c": "92d69094f58e3f11c111b821375b854fe8a8e68fec36c8dd0f3f0ac6980649a9",
    "fdt_check.c": "17475451c6fece9b27097b3a3709540299e2316ca33a1c37605b97230ff31c7e",
    "libfdt.h": "4667c976a8fab4c881dabcb0a279a3b1666e6d9b72e4a838bdf705a81e390d02",
    "libfdt_env.h": "273bb264cacd60bb005cfa558bee084558469b9107eaf40d7e1362571ed1bc94",
    "libfdt_internal.h": "7c29a6e30115cdd0a30fb4014c7674ead0d4bd39b9989bed46acb4f838bbd4e8",
    "fdt.h": "60269146c0f49a3da5e260763f4c59ff3257bc1ca01d0b11784ded6d2cb07492",
}

if __name__ == "__main__":
    check(PINS)
    check({str(root/k): v for k, v in LIB.items()})
    check({"runtime.c": "56c578764e932a81a2adc07442ddbf41fb7bd11685dcf79c1221325008ae2bd3"})
    work = Path("gate-obj")
    work.mkdir()
    (work/"stdlib.h").write_text("")
    (work/"string.h").write_text("""#include <stddef.h>
size_t strlen(const char *);
size_t strnlen(const char *, size_t);
char *strrchr(const char *, int);
int memcmp(const void *, const void *, size_t);
void *memchr(const void *, int, size_t);
void *memcpy(void *, const void *, size_t);
void *memmove(void *, const void *, size_t);
""")
    for f in ["gate.c", "runtime.c", "fdt.c", "fdt_check.c", "fdt_ro.c"]:
        source = root/f if f in LIB else Path(f)
        subprocess.run(["clang", "--target=aarch64-windows-msvc", "-Oz", "-Wall", "-Werror",
                        "-ffreestanding", "-fno-builtin", "-ffunction-sections", "-I"+str(root),
                        "-I"+str(work), "-c", source, "-o", work/(Path(f).stem+".obj")], check=True)
