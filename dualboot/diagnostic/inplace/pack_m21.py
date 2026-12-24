# SPDX-License-Identifier: MIT
"""Offline #M21 image. Require exact #M20 and allow only the three substitutions."""
from pathlib import Path
import struct
import tempfile

from pack import DISK_SIZE, FILES, MB, PAGE, require, run, verify_disk
import pack_m20 as prev
from pack_m20 import DTB, KSIZE, OFFSET, FAT, N, REPORT, SIZE, assemble, board_table, checked

EMPTY = struct.pack("<Q", 0x313259554d55594d) + bytes(184)
STUB = "d79ffcfbdf00c3747f9b9875995543beeed456c0efb06b7b9886cb4774bcded5"
FD = "4bfd5f0606026039c4059c83ae0b4e8bc62f7f8236628ffd047077fec11c1209"
IMAGE = "d6ac000da970a1921ff381e85cf3b263151b387bec93ba9ff352d0f6b24bee9b"
DISK = "c7956dc94365dec2b073604eef79ce31555d43b6a0dddb0accdd980d12f58dfa"
TRIAL = "92d5b0698c2acf941ba89019c68f2ec11835f3ccc08163dbecbedbf0c611b8ec"


def candidate(base, stub, fd, image):
    checked(base, SIZE, prev.TRIAL)
    checked(stub, N, STUB)
    checked(fd, 3*MB, FD)
    checked(image, KSIZE, IMAGE)
    old = board_table(checked(base[PAGE+N:FAT], 3*MB, prev.FD), 40)
    new = board_table(fd, 41)
    require(new == old[:20] + [
        (b"MuyuLow", 0xb1000000, 0x5000000, 1, 0, 7355399, 7, 1),
        (b"MuyuOriginal", 0xb6000000, 0x2000000, 1, 0, 7355399, 0, 1),
        (b"DXE_Heap", 0xb8000000, 0x10000000, 1, 0, 7355399, 7, 1)] + old[22:],
        "compiled board map")
    disk = checked(base[FAT:FAT+DISK_SIZE], DISK_SIZE, prev.DISK)
    checked(disk[OFFSET:OFFSET+KSIZE], KSIZE, prev.IMAGE)
    disk = checked(disk[:OFFSET]+image+disk[OFFSET+KSIZE:], DISK_SIZE, DISK)
    old_entry = base[PAGE:PAGE+N]
    require(not any(stub[0x4000:]) and stub[:16] == old_entry[:16] and stub[24:0x218] == old_entry[24:0x218]
            and stub[0x220:0x230] == old_entry[0x220:0x230], "entry geometry and copy")
    require(disk.count(EMPTY) == 1 and disk.index(EMPTY) == REPORT and
            struct.unpack_from("<QQ", stub, 0x210) == (0xc8000000+REPORT, int.from_bytes(EMPTY[:8], "little")),
            "empty report")
    dt = checked(base[FAT+DISK_SIZE:][:66634], 66634, DTB)
    require(image.count(dt) == 1 and disk.count(image) == 1, "DTB or Image")
    return checked(assemble(stub, fd, disk, dt), SIZE, TRIAL)


def build():
    base, stub, fd, image = (Path(n).read_bytes() for n in
                             ["ram04-m20.img", "Entry21.bin", "SILICIUM_UEFI.fd", "Image"])
    result = candidate(base, stub, fd, image)
    p = Path("ram04-m21.img")
    with p.open("xb") as f:
        f.write(result)
    r = checked(p.read_bytes(), SIZE, TRIAL)
    require(r[:PAGE] == base[:PAGE] and r[FAT+DISK_SIZE:] == base[FAT+DISK_SIZE:] and
            r[PAGE+N:FAT] == fd and SIZE < 64*MB, "v4 header / FD / tail")
    disk = checked(r[FAT:FAT+DISK_SIZE], DISK_SIZE, DISK)
    with tempfile.TemporaryDirectory() as tmp:
        fat = Path(tmp)/"fat"
        fat.write_bytes(disk)
        run("fsck.fat", "-n", fat)
        verify_disk(fat, FILES)
    prior = base[FAT+OFFSET:FAT+OFFSET+KSIZE]
    require(r[:PAGE]+base[PAGE:FAT]+disk.replace(image, prior)+r[FAT+DISK_SIZE:] == base, "inverse #M20")
    print("PASS", SIZE, TRIAL, "header, board map, FAT, DTB, report, inverse #M20")


if __name__ == "__main__":
    build()
