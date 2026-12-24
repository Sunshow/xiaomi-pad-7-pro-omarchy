# SPDX-License-Identifier: MIT
"""Build a temporary, Linux-only boot of #M27 to compare two private records. No slot or storage commands."""
from pathlib import Path
import os
import struct
import tempfile

from pack import DISK_SIZE, PAGE, make_disk, require, verify_disk
from pack_m21 import checked, EMPTY, FAT, OFFSET, SIZE, DTB
import pack_m26 as prev

REPORT = 0x2690000
TRIAL = "75bb44db5552a9dc1def14cd8204009cffc569259d1e343857b2ba52a5d6d8c9"
DISK = "2456bb85469630ca3cbf9e9f23e3d0538aa444f8623478dda047761e440d7e37"
APPS = {
    "board": (40282624, "0d5e7a0fa8ae1d43a48a130d57084e9eea8e498d6c904ad866428c4f10d9d03e"),
    "el1": (40267264, "0cfc17613c21a91fc654f98a9dba5cb76cc8544336a8762979994cb640cbc2fd"),
    "el2": (40267264, "c97faf64909ff6afbd7d082a8eabb74ead0053b9dfc17107805f2efd443ea8c8"),
}


def disk_for(level, wd):
    os.environ.update(SOURCE_DATE_EPOCH="1797986544", TZ="UTC")
    app = "loader-" + level + ".efi"
    data = checked(Path(app).read_bytes(), *APPS[level])
    checked(Path("muyu.dtb").read_bytes(), 66634, DTB)
    checked(Path("unixnu.toml").read_bytes(), 502,
            "aa3894dfe41f168154576a1e70591b2f689ea052772e4449bba95ef6905019ac")
    files = {"unixnu.toml": "UniXNU/unixnu.toml", app: "muyu/Image", "muyu.dtb": "muyu/muyu.dtb"}
    path = wd/"source.fat"
    make_disk(path, files, DISK_SIZE)
    verify_disk(path, files)
    disk = path.read_bytes()
    require(disk.count(data) == 1 and disk.index(data) == OFFSET and
            disk.count(EMPTY) == 1 and disk.index(EMPTY) == OFFSET + data.index(EMPTY), "FAT placement")
    return disk


def candidate(base, disk):
    checked(base, SIZE, prev.TRIAL)
    checked(disk, DISK_SIZE, DISK)
    require(disk.count(EMPTY) == 1 and disk.index(EMPTY) == REPORT, "report offset")
    pos = PAGE + 0x210
    require(struct.unpack_from("<QQ", base, pos) == (0xc8000000+prev.REPORT, int.from_bytes(EMPTY[:8], "little")),
            "original entry")
    data = bytearray(base)
    struct.pack_into("<Q", data, pos, 0xc8000000+REPORT)
    data[FAT:FAT+DISK_SIZE] = disk
    result = checked(bytes(data), SIZE, TRIAL)
    data[pos:pos+8] = base[pos:pos+8]
    data[FAT:FAT+DISK_SIZE] = base[FAT:FAT+DISK_SIZE]
    require(data == base, "header, entry code, FD or tail")
    return result


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as d:
        disk = disk_for("board", Path(d))
    base = Path("ram04-m26.img").read_bytes()
    result = candidate(base, disk)
    for i, buf in enumerate([base, disk]):
        for bad in [buf[:-1], buf[:-1] + bytes([buf[-1]^1])]:
            args = [base, disk]
            args[i] = bad
            try:
                candidate(*args)
            except ValueError:
                continue
            raise ValueError("damaged package accepted")
    for path, data in [("ram04-m27.img", result), ("board27.fat", disk)]:
        with Path(path).open("xb") as f:
            f.write(data)
        require(Path(path).read_bytes() == data, path)
    print("PASS", TRIAL, SIZE, "reversible, original firmware, four rejections")
