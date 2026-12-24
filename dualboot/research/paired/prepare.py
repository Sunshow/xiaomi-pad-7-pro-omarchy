# SPDX-License-Identifier: MIT
"""Compress only temporary virtual Linux payloads and a dormant stock GKI."""
from pathlib import Path
from hashlib import sha256
from tempfile import TemporaryDirectory
import subprocess
import zlib

from pack import require
from pack_m21 import EMPTY, OFFSET, REPORT, IMAGE, KSIZE, DTB, checked

tool = Path("/project/Mu_Basecore/BaseTools/Source/C/bin/TianoCompress")
require(sha256(tool.read_bytes()).hexdigest() ==
        "a1f38cdba08e9de7f63b7907d676ddb3fa7855238b629635804e02b8388cfc3d", "codec")


def compress(data):
    with TemporaryDirectory() as tmp:
        path = Path(tmp)
        (path/"in").write_bytes(data)
        for args in [["-e", "--uefi", "-o", "z", "in"], ["-d", "--uefi", "-o", "out", "z"]]:
            subprocess.run([tool, *args], check=True, cwd=path)
        require(data == (path/"out").read_bytes(), "roundtrip")
        return (path/"z").read_bytes()


gki = checked(Path("gki.raw").read_bytes(), 35817984,
              "276924ebf7ce7594dadb2fea9bae554ec8ebd9447b67d091c99840c0da80ecd1")
packed = checked(compress(gki), 14774505, "94fea6eba8152804c2ab93f7fbec44e0d81ea23198b8f1f95b679f0024f14130")
Path("GKI.z").write_bytes(packed)
base = checked(Path("Image").read_bytes(), KSIZE, IMAGE)
old = checked(Path("muyu.dtb").read_bytes(), 66634, DTB)
record = checked(Path("report21.bin").read_bytes(), len(EMPTY),
                 "e156b6c9066b49892a038c44712378f70ae7f3ea6c19ec0805aad00c925bd712")
require(base.count(old) == 1 and base.count(EMPTY) == 1 and base.index(EMPTY) == REPORT-OFFSET, "inputs")
for label, pin in [
    ("stock-tree", None),
    ("el1", "ab67cc3069fa132490f70d6214be0e5033ab5937ff103811ff7664cff5b3358a"),
    ("el2", "9da0f0b93f76f0b5074d759704b703d0ad63a992d4a0acc354e151e893e0b177"),
]:
    image = base
    if pin:
        dt = Path("inplace-"+label+".dtb").read_bytes()
        require(sha256(dt).hexdigest() == pin and len(dt) < len(old), "virt")
        image = base.replace(old, dt.ljust(len(old), b"\0")).replace(EMPTY, record)
    z = compress(image)
    print(label, len(z), sha256(z).hexdigest(), hex(zlib.crc32(z)), hex(zlib.crc32(image)),
          "Linux+GKI", len(z)+len(packed))
    if pin:
        Path("linux-"+label+".z").write_bytes(z)
