# SPDX-License-Identifier: MIT
"""Build a temporary, Linux-only boot of #M29 from the complete #M28 package.

No slot or storage commands are performed. Pin the tested parent package
and verify that only the replacement disk and its report pointer differ.
"""
from pathlib import Path
import os
import struct
import tempfile

from pack import DISK_SIZE, PAGE, make_disk, require, verify_disk
from pack_m21 import checked, EMPTY, FAT, OFFSET, SIZE, DTB
import pack28 as prev

REPORT = 0x2690c00
TRIAL = "40009f531ac11012ab5bff9e4c0ce4735432412eb713fb56b9b560e39c196ebf"
DISK = "46dfc64bf12d6a48dd9193c97dae8662edc7e929e71fa931b35b2f2c1a37714f"
APPS = {
    "board": (40285696, "f7b115ac8684ee58d9045bd7a5766137de10e0fc4a7c1da731207d83946eefc1"),
    "el1": (40271360, "4e69c574ca6c6d59aa0fa6a72739c8db73ed3c6b21816ceb8123f9a8e6cbfa7b"),
    "el2": (40271360, "db23eb8da77cbd03ffb0dd17e553d407e8bf37e3e5dcaf065f92a96a6d4b1697"),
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
    base = Path("ram04-m28.img").read_bytes()
    result = candidate(base, disk)
    for i, buf in enumerate([base, disk]):
        for bad in [buf[:-1], buf[:-1] + bytes([buf[-1]^1])]:
            args = [base, disk]
            args[i] = bad
            try:
                checked(candidate(*args), SIZE, TRIAL)
            except ValueError:
                continue
            raise ValueError("damaged package accepted")
    for path, data in [("ram04-m29.img", result), ("board29.fat", disk)]:
        with Path(path).open("xb") as f:
            f.write(data)
        require(Path(path).read_bytes() == data, path)
    print("PASS", TRIAL, SIZE, "reversible, original firmware, four rejections")
