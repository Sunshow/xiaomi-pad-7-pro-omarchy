# SPDX-License-Identifier: MIT
"""Offline RAM / 04 menu with board reservation and #M20 geometry report."""
from pathlib import Path
import struct
import tempfile

from pack import DISK_SIZE, FILES, MB, PAGE, require, run, verify_disk
import pack_m19 as prev
from pack_m19 import DTB, KSIZE, OFFSET, assemble, checked

N, SIZE = 0x8000, 67018752
FAT = PAGE + N + 3*MB
REPORT = OFFSET + 0x1d59040
EMPTY = struct.pack("<Q", 0x303259554d55594d) + bytes(184)
STUB = "be00a192786a571572a89a4449523dd1dcc76dd09a4b56cc52aafe6121f76949"
FD = "0d0bb866868658e0ed78c24661a4c34993287ab9c80ee6e5c6be3d981e93961a"
IMAGE = "fd28ef0e000d1b2818da4d85a60480735df747be806b08f2261c48243a29b286"
DISK = "1196365cd57b22579b822fc7803921db0057783ee8dcebc9e3613e686b680b63"
TRIAL = "a13d50ef048a3e704041f1c4194e78d26ad0512daaad0ca6fde92ea55c58b906"


def board_table(fd, count):
    table = struct.Struct("<32sQQIIIIQ")
    require(fd.index(b"RSRV0\0") == 44064, "board map")
    rows = [table.unpack_from(fd, 44064 + i*table.size) for i in range(count)]
    require(rows[-1][0].rstrip(b"\0") == b"APSS_HM", "last region")
    return [(r[0].rstrip(b"\0"), *r[1:]) for r in rows]


def candidate(original, stub, fd, image):
    checked(original, prev.SIZE, prev.TRIAL)
    checked(stub, N, STUB)
    checked(fd, 3*MB, FD)
    checked(image, KSIZE, IMAGE)
    old_fd = checked(original[PAGE+prev.N:prev.FAT], 3*MB, prev.FD)
    old_map = board_table(old_fd, 39)
    new_map = board_table(fd, 40)
    require(old_map[20] == (b"DXE_Heap", 0xb1000000, 0x17000000, 1, 0, 7355399, 7, 1), "heap")
    require(new_map == old_map[:20] + [
        (b"DXE_Heap", 0xb1000000, 0x15000000, 1, 0, 7355399, 7, 1),
        (b"MuyuStage", 0xc6000000, 0x2000000, 1, 0, 7355399, 0, 1)] + old_map[21:],
        "compiled board map")
    require(new_map[22][0:3] == (b"MuyuPayload", 0xc8000000, 0x4000000), "payload")
    old = checked(original[prev.FAT:prev.FAT+DISK_SIZE], DISK_SIZE, prev.DISK)
    checked(old[OFFSET:OFFSET+KSIZE], KSIZE, prev.IMAGE)
    dt = checked(original[prev.FAT+DISK_SIZE:][:66634], 66634, DTB)
    disk = checked(old[:OFFSET]+image+old[OFFSET+KSIZE:], DISK_SIZE, DISK)
    require(disk.count(EMPTY) == 1 and disk.index(EMPTY) == REPORT and
            struct.unpack_from("<QQ", stub, 0x210) == (0xc8000000+REPORT, int.from_bytes(EMPTY[:8], "little")),
            "RAM disk marker")
    require(stub[16:24] == bytes(8) and not any(stub[0x4000:]) and image.count(dt) == 1,
            "stack or DTB")
    return checked(assemble(stub, fd, disk, dt), SIZE, TRIAL)


def build():
    base = Path("ram04-m19.img").read_bytes()
    stub = Path("Entry20.bin").read_bytes()
    fd = Path("SILICIUM_UEFI.fd").read_bytes()
    image = Path("Image").read_bytes()
    target = Path("ram04-m20.img")
    trial = candidate(base, stub, fd, image)
    with target.open("xb") as f:
        f.write(trial)
    data = checked(target.read_bytes(), SIZE, TRIAL)
    end = PAGE + struct.unpack_from("<Q", data, PAGE+16)[0]
    disk = checked(data[FAT:end], DISK_SIZE, DISK)
    dt = checked(data[end:end+66634], 66634, DTB)
    require(SIZE < 64*MB and data[:8] == b"ANDROID!" and data[12:PAGE] == base[12:PAGE] and
            struct.unpack_from("<I", data, 8)[0] == end+len(dt)-PAGE and
            not any(data[end+len(dt):]) and data[PAGE+N:FAT] == fd and
            data[PAGE:PAGE+16]+bytes(8)+data[PAGE+24:PAGE+N] == stub, "header / payload")
    require(disk.count(image) == 1 and disk.index(image) == OFFSET, "kernel")
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "disk"
        p.write_bytes(disk)
        run("fsck.fat", "-n", p)
        verify_disk(p, FILES)
    prior = base[prev.FAT+OFFSET:prev.FAT+OFFSET+KSIZE]
    require(assemble(base[PAGE:PAGE+prev.N], base[PAGE+prev.N:prev.FAT],
                     disk.replace(image, prior), dt) == base, "inverse #M19")
    print("PASS", TRIAL, SIZE, "board map, v4, firmware, FAT, DTB, report, inverse #M19")


if __name__ == "__main__":
    build()
