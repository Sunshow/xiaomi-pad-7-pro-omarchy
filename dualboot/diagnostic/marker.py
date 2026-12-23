"""Make the RAM / 05 + #M6 handoff control from three exact local files."""
# SPDX-License-Identifier: MIT
import argparse
import hashlib
import os
from pathlib import Path
import stat

RAM05 = "a95bf2dcd01ec0462ea6a797147b226b3ee16cb54ecae59c60594f286d05de00"
PRODUCTION = "6dfe762033e2ccacd2885ceb7b2604d420bf991814d63a0d829826e58cc26935"
MARKED = "452eeff721848f9e0031b9e9c78bd04ee0aa48bd7535b9e42ceb17f826e48cce"
CONTROL = "df0381a5a2f9ed0dae3331468543d72f76f47e2f705a14473f9dca2caa1f99cf"
IMAGE_SIZE = 63_443_456
BOOT_SIZE = 67_010_560
IMAGE_OFFSET = 0x32D2C0
FAT_START = 4096 + 25_280 + 3 * 1024 * 1024
FAT_END = FAT_START + 0x3CD0000


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def read_checked(path, size, expected):
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_size == size, f"unexpected file or size: {path}")
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as f:
        require(os.path.samestat(info, os.fstat(f.fileno())), "input changed")
        data = f.read(size + 1)
    require(len(data) == size and hashlib.sha256(data).hexdigest() == expected,
            f"digest mismatch: {path}")
    return data


def build(original, production, marked, output):
    boot = read_checked(original, BOOT_SIZE, RAM05)
    old = read_checked(production, IMAGE_SIZE, PRODUCTION)
    new = read_checked(marked, IMAGE_SIZE, MARKED)
    start, end = IMAGE_OFFSET, IMAGE_OFFSET + IMAGE_SIZE
    require(FAT_START < start < end <= FAT_END and boot[start:end] == old and boot.count(old) == 1,
            "expected exactly one contiguous #11 Image in RAM / 05 FAT16")
    # System.map locates the live linux_banner and init_uts_ns. The earlier
    # temporary banner has no build number and must remain unmodified.
    check = bytearray(new)
    for offset in (0x1734DAD, 0x3C15F03):
        require(old.startswith(b"#11 SMP ", offset) and new.startswith(b"#M6 SMP ", offset),
                "unexpected version string")
        check[offset+1:offset+3] = b"11"
    note = 0x1C6FCBC
    require(new[note-4:note] == b"GNU\0", "missing GNU build ID")
    check[note:note+20] = old[note:note+20]
    require(check == old, "unrelated kernel changes")
    candidate = boot[:start] + new + boot[end:]
    require(hashlib.sha256(candidate).hexdigest() == CONTROL, "unexpected result")
    with output.open("xb") as f:
        f.write(candidate)
    require(read_checked(output, BOOT_SIZE, CONTROL) == candidate, "readback")
    print(CONTROL, BOOT_SIZE, output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("ram05", "production", "marked", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    build(args.ram05, args.production, args.marked, args.output)
