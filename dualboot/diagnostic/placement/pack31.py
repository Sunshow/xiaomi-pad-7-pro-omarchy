# SPDX-License-Identifier: MIT
"""Build a temporary, Linux-only boot of #M31 from the complete #M30 package.

No slot or storage commands are performed. Pin the tested parent package
and verify that only the replacement disk and its report pointer differ.
"""
from pathlib import Path
import os
import struct
import tempfile

from pack import DISK_SIZE, PAGE, make_disk, require, verify_disk
from pack_m21 import checked, EMPTY, FAT, OFFSET, SIZE, DTB
import pack30 as prev

REPORT = 0x34a8a00
TRIAL = "09e27899e15e39f5ad301b68820246713529e103de80076ab3fb728498bbbb22"
DISK = "e1f9f10e9acb8a0a752913f459c7f1731611f8786ab0155b5d6ba617ca8bfc9b"
APPS = {
    "board": (55063552, "bfa73308075497caefd0941acbe49791d304483de184248cb47f0bd68af315cc"),
    "el1": (55049216, "51804c1c9aa9343ba99e6dc288f81c0d4fbfe78e6fdbee247831341963b75e17"),
    "el2": (55049216, "ef0f5e983b586021cc659e5728027c96a1f6b52035d9040f09853f1230e6eaa7"),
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
    base = Path("ram04-m30.img").read_bytes()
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
    for path, data in [("ram04-m31.img", result), ("board31.fat", disk)]:
        with Path(path).open("xb") as f:
            f.write(data)
        require(Path(path).read_bytes() == data, path)
    print("PASS", TRIAL, SIZE, "reversible, original firmware, four rejections")
