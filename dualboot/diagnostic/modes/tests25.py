# SPDX-License-Identifier: MIT
"""Extend the pinned Linux-only #M23 tests to check two 16-bit fields."""
from hashlib import sha256
from pathlib import Path


def adapt(kind, pin, edits):
    src = Path(kind + "_m23.py").read_bytes()
    if sha256(src).hexdigest() != pin:
        raise ValueError(kind)
    s = src.decode().replace("M23", "M25")
    for before, after in [("pack_m23", "pack_m25"), ("ram04-m23.img", "ram04-m25.img"), *edits]:
        if s.count(before) != 1:
            raise ValueError(before)
        s = s.replace(before, after)
    dest = Path(kind + "_m25.py")
    compile(s, dest, "exec")
    with dest.open("x") as f:
        f.write(s)


adapt("entry", "93256e39db15df42f6ee6fdacea37058607235ba443500c9ec9975f14af543a3", [
    ('"ram04-m22.img", "board23.fat"', '"ram04-m24.img", "board25.fat"'),
])
adapt("handoff", "46b35f1d939847e51ed66347b65ad2d911da780387c262275d67df8f8080e939", [
    ("from compress import", "from compress25 import"),
    ('            require(raw[:112]', '''            valid = reserved and mode not in ("flip-dt", "flip-rd")
            # simulate.py ends its artificial trailer with three extra NULs.
            # It should not be read by the unpadded mode diagnostic.
            n, cmd, cfg = (1, 1, 0) if valid else (0, 0, 0)
            record = bytearray(record)
            require(record[60:64]+record[68:72] == bytes(8), "fields already set")
            struct.pack_into("<I", record, 60, n)
            struct.pack_into("<HH", record, 68, cmd, cfg)
            print("mode fields", struct.unpack_from("<I", raw, 60), struct.unpack_from("<HH", raw, 68))
            require(raw[:112]'''),
    ("    for msg in expected:", '''    expected.append(f"M25 args={n} cmd={cmd:04x} cfg={cfg:04x}")
    for msg in expected:'''),
])
