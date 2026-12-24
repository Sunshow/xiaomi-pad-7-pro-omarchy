# SPDX-License-Identifier: MIT
"""Offline RAM / 04 menu with a cache-safe copy and the #M19 kernel."""
from hashlib import sha256
from pathlib import Path
import struct
import tempfile

from pack import DISK_SIZE, FILES, HDR, MB, PAGE, padded, require, run, verify_disk

ORIGINAL = "a4c92595807f9dc6c080f0ad3fd8be1e374550d2865d74086e3ffced8d572197"
SHIM = "227d1c9e672a1528d934a3b0d5a4bf11aab9c39a56ca82fbfd050f702d0a4d84"
FD = "da58bef55a5d1aedcd7b16c6b390afd90384ab5fdd146b2d2f6c582470c0f38b"
DTB = "66357910795f5b142fe307973620b1255ec213249c2a5c42b32c845c1de6d466"
PROD = "6dfe762033e2ccacd2885ceb7b2604d420bf991814d63a0d829826e58cc26935"
IMAGE = "50331f1e0f4c5e4e0ec2bcaedad0c2ce0b51dbc79d1b5dde6846cf90ef30d3a2"
DISK = "bf8d6c22bfcf226ad08ae28402770c17f426e839469428ffe25ce874126a02b9"
TRIAL = "d7b3cb8957e23e244901bacbb190987e769e91e1770c59eba82a32775f7d4948"
SIZE, KSIZE, N = 67010560, 63443456, 25280
FAT = PAGE + N + 3 * MB
# Measured on RAM / 04. RAM / 05 has a different directory layout.
OFFSET = 0x25800


def checked(data, length, expected):
    require(len(data) == length and sha256(data).hexdigest() == expected, expected)
    return data


def assemble(entry, fd, disk, dt):
    end = len(entry) + len(fd) + len(disk)
    kernel = entry[:16] + struct.pack("<Q", end) + entry[24:] + fd + disk + dt
    return padded(HDR.pack(b"ANDROID!", len(kernel), 0, 469762474, 1584,
                           0, 0, 0, 0, 4, b"", 0)) + padded(kernel)


def candidate(old, stub, image):
    checked(old, 66985984, ORIGINAL)
    checked(stub, N, SHIM)
    checked(image, KSIZE, IMAGE)
    require(stub[16:24] == bytes(8) and not any(stub[0x180:]), "entry padding")
    fd = checked(old[PAGE+320:0x301140], 3*MB, FD)
    disk = old[0x301140:0x3fd1140]
    dt = checked(old[0x3fd1140:][:66634], 66634, DTB)
    require(image.count(dt) == 1 and len(disk) == DISK_SIZE, "DTB or geometry")
    checked(disk[OFFSET:OFFSET+KSIZE], KSIZE, PROD)
    disk = disk[:OFFSET] + image + disk[OFFSET+KSIZE:]
    checked(disk, DISK_SIZE, DISK)
    return checked(assemble(stub, fd, disk, dt), SIZE, TRIAL)


def build():
    old = Path("ram04.img").read_bytes()
    stub = Path("MuyuBoot.bin").read_bytes()
    image = Path("Image").read_bytes()
    target = Path("ram04-m19.img")
    with target.open("xb") as f:
        f.write(candidate(old, stub, image))
    data = checked(target.read_bytes(), SIZE, TRIAL)
    end = PAGE + struct.unpack_from("<Q", data, PAGE+16)[0]
    fd = checked(data[PAGE+N:FAT], 3*MB, FD)
    disk = checked(data[FAT:end], DISK_SIZE, DISK)
    dt = checked(data[end:end+66634], 66634, DTB)
    require(data[PAGE:PAGE+16] + bytes(8) + data[PAGE+24:PAGE+N] == stub, "entry")
    require(struct.unpack_from("<I", data, 8)[0] == end-PAGE+len(dt) and
            data[end:] == padded(data[PAGE:end]+dt)[end-PAGE:] and SIZE < 64*MB, "v4")
    require(disk.count(image) == 1 and disk.index(image) == OFFSET, "Image offset")
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "disk"
        path.write_bytes(disk)
        run("fsck.fat", "-n", path)
        verify_disk(path, FILES)
    production = checked(Path("production").read_bytes(), KSIZE, PROD)
    require(assemble(old[PAGE:PAGE+320], fd, disk.replace(image, production), dt) == old,
            "inverse RAM / 04")
    print("PASS", TRIAL, len(data), "v4, FD, FAT, Image, DTB, inverse RAM / 04")


if __name__ == "__main__":
    build()
