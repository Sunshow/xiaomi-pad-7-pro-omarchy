# SPDX-License-Identifier: MIT
"""Build a temporary, Linux-only boot of #M26 to observe mode flags. No slot or storage commands."""
from pathlib import Path
import os
import struct
import tempfile

from pack import DISK_SIZE, PAGE, make_disk, require, verify_disk
from pack_m21 import checked, EMPTY, FAT, OFFSET, SIZE, DTB
import pack_m25 as prev

REPORT = 0x268f400
TRIAL = "d05b400ee26428b058886bd110e76365d06ab522aea5d9d93f289fad44f4b22b"
DISK = "543686c2164bd787270305e01e166d53e56031e1ea2f1ec3d6f4b745d2edb3ed"
APPS = {
    "board": (40279552, "5df0c722e61f8786d13fc1efe82cc9f7a30551056afe0548299b1af580f8d169"),
    "el1": (40264192, "69f0e7ff640011e2dddb09ae19ad25557c10fcf11b609a3fbeaf196f7ece1fec"),
    "el2": (40264192, "96cdc2dfdd450eb1e767a461923fb954aa6be36c66ea041823df2171f2b4054d"),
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
    base = Path("ram04-m25.img").read_bytes()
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
    for path, data in [("ram04-m26.img", result), ("board26.fat", disk)]:
        with Path(path).open("xb") as f:
            f.write(data)
        require(Path(path).read_bytes() == data, path)
    print("PASS", TRIAL, SIZE, "reversible, original firmware, four rejections")
