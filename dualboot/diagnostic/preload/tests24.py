# SPDX-License-Identifier: MIT
"""Extend pinned #M23 QEMU assertions for the isolated preload."""
from hashlib import sha256
from pathlib import Path


def adapt(kind, pin, edits):
    src = Path(kind + "_m23.py").read_bytes()
    if sha256(src).hexdigest() != pin:
        raise ValueError(kind)
    s = src.decode().replace("M23", "M24")
    for before, after in [("pack_m23", "pack_m24"), ("ram04-m23.img", "ram04-m24.img"), *edits]:
        if s.count(before) != 1:
            raise ValueError(before)
        s = s.replace(before, after)
    dest = Path(kind + "_m24.py")
    compile(s, dest, "exec")
    with dest.open("x") as f:
        f.write(s)


adapt("entry", "93256e39db15df42f6ee6fdacea37058607235ba443500c9ec9975f14af543a3", [
    ('"ram04-m22.img", "board23.fat"', '"ram04-m23.img", "board24.fat"'),
])
adapt("handoff", "46b35f1d939847e51ed66347b65ad2d911da780387c262275d67df8f8080e939", [
    ("from compress import", "from compress24 import"),
    ('"el2", "a710")', '"el2", "a710", "corrupt-gki")'),
    ('"bad-packed", "bad-report")', '"bad-packed", "bad-report", "corrupt-gki", "bad-bits")'),
    ('        if mode == "bad-report":', '''        if mode == "corrupt-gki":
            fat[fat.index(Path("GKI.z").read_bytes())+9000000] ^= 1
        if mode == "bad-bits":
            fat[pos+60] ^= 1
        if mode == "bad-report":'''),
    ('            require(raw[:112]', '''            bits = 0 if mode == "corrupt-gki" else 0x3ff
            record = bytearray(record)
            require(record[60:64] == bytes(4), "preload field already populated")
            struct.pack_into("<I", record, 60, bits)
            print("preload", raw[60:64].hex())
            require(raw[:112]'''),
    ("    for msg in expected:", '''    expected.append(f"M24 preload={bits:03x}")
    for msg in expected:'''),
])
