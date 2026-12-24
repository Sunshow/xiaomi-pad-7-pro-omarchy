# SPDX-License-Identifier: MIT
"""Adapt only the reviewed #M26 tests. Read back the private area before /init."""
from hashlib import sha256
from pathlib import Path


def adapt(kind, pin, edits):
    src = Path(kind + "_m26.py").read_bytes()
    if sha256(src).hexdigest() != pin:
        raise ValueError(kind)
    s = src.decode().replace("M26", "M27")
    for before, after in [("pack_m26", "pack_m27"), ("ram04-m26.img", "ram04-m27.img"), *edits]:
        if s.count(before) != 1:
            raise ValueError(before)
        s = s.replace(before, after)
    dest = Path(kind + "_m27.py")
    compile(s, dest, "exec")
    with dest.open("x") as f:
        f.write(s)


adapt("entry", "5bac316447bddbee553cde05778d4e901376014d4a46cb9c6898db9bf4f8e5a1", [
    ('"ram04-m25.img", "board26.fat"', '"ram04-m26.img", "board27.fat"'),
])
adapt("handoff", "0d6da9b57da722253cf6503005e0cdc48960e7e38d264cea7a7a1ef79deda6e6", [
    ("from compress26 import", "from compress27 import"),
    ("0x1c80a74", "0x1c814cc"),
    ("0x1d597b0", "0x1d59b40"),
    ("+ 0x1d59040, 1072", "+ 0x1d59040, 1984"),
    ("b[192:] == bytes(880)", "b[192:] == bytes(1792)"),
    ("        if not checked_clear and b\"M27 XBC=\" in messages:",
     "        if not checked_clear and b\"M27 tree=\" in messages:"),
    ("    for msg in expected:", '''        tree, line, shape, trial, shadow = int(valid), int(valid), 0, 255, 0
        expected.append(f"M27 tree={tree:04x} line={line:04x} shape={shape:02x} trial={trial:02x} copy={shadow:05x}")
    for msg in expected:'''),
])
