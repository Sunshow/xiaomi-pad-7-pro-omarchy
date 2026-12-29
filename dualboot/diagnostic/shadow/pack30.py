# SPDX-License-Identifier: MIT
"""Build a temporary, Linux-only boot of #M30 from the complete #M29 package.

No slot or storage commands are performed. Pin the tested parent package
and verify that only the replacement disk and its report pointer differ.
"""
from pathlib import Path
import os
import struct
import tempfile

from pack import DISK_SIZE, PAGE, make_disk, require, verify_disk
from pack_m21 import checked, EMPTY, FAT, OFFSET, SIZE, DTB
import pack29 as prev

REPORT = 0x2691200
TRIAL = "75ad3b3a0525d7992e115279d38d825b3f42df4e819424841e4942d41ac5a128"
DISK = "838d5abd0f412fdc0e0f48bdb340cdc87d6a3c0974e12a0f2c8c0f0a231c0042"
APPS = {
    "board": (40287232, "f872959de69020cc5d1688b1f78383c717c7539e6cd4c6fa081fc7ac28f3a386"),
    "el1": (40272384, "bcbc549d7e7354e057e1a66bd4706f91d586b69f28a4de48872f374bfaf15285"),
    "el2": (40272384, "b38737afe14427a5504ffed883d11c00222b5d31ec5a6712768c2fcee60c67b0"),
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
    base = Path("ram04-m29.img").read_bytes()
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
    for path, data in [("ram04-m30.img", result), ("board30.fat", disk)]:
        with Path(path).open("xb") as f:
            f.write(data)
        require(Path(path).read_bytes() == data, path)
    print("PASS", TRIAL, SIZE, "reversible, original firmware, four rejections")
