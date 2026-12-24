# SPDX-License-Identifier: MIT
"""Produce reproducible Linux payloads with one built-in DT each."""
from hashlib import sha256
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import zlib

from pack import require
from pack_m21 import DTB, EMPTY, OFFSET, REPORT, KSIZE, checked

IMAGE = "e14da66ea30f3a2db337dd34087be8d9dd233b37501495e6bd5ced428021ae93"
TOOL = Path("/project/Mu_Basecore/BaseTools/Source/C/bin/TianoCompress")
DT = {"el1": "ab67cc3069fa132490f70d6214be0e5033ab5937ff103811ff7664cff5b3358a",
      "el2": "9da0f0b93f76f0b5074d759704b703d0ad63a992d4a0acc354e151e893e0b177"}


def kernel(level):
    raw = checked(Path("Image").read_bytes(), KSIZE, IMAGE)
    old = checked(Path("muyu.dtb").read_bytes(), 66634, DTB)
    require(raw.count(old) == 1 and raw.count(EMPTY) == 1 and raw.index(EMPTY) == REPORT-OFFSET, "input")
    if level == "board":
        return raw
    dt = Path("inplace-" + level + ".dtb").read_bytes()
    require(sha256(dt).hexdigest() == DT[level] and len(dt) < len(old), "test DT")
    return raw.replace(old, dt.ljust(len(old), b"\0"))


def compress(level):
    require(sha256(TOOL.read_bytes()).hexdigest() ==
            "a1f38cdba08e9de7f63b7907d676ddb3fa7855238b629635804e02b8388cfc3d", "codec")
    raw = kernel(level)
    with TemporaryDirectory() as tmp:
        wd = Path(tmp)
        (wd/"in").write_bytes(raw)
        for args in [["-e", "--uefi", "-o", "z", "in"], ["-d", "--uefi", "-o", "out", "z"]]:
            subprocess.run([TOOL, *args], check=True, cwd=wd)
        require((wd/"out").read_bytes() == raw, "decompressed bytes")
        z = (wd/"z").read_bytes()
    print(level, len(z), sha256(z).hexdigest(), hex(zlib.crc32(z)), hex(zlib.crc32(raw)))
    with Path("linux-" + level + ".z").open("xb") as f:
        f.write(z)


if __name__ == "__main__":
    for label in ("board", *DT):
        compress(label)
