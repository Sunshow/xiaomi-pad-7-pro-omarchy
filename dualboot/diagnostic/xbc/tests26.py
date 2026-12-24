# SPDX-License-Identifier: MIT
"""Extend hash-pinned #M25 virtual tests to observe the new private fields."""
from hashlib import sha256
from pathlib import Path


def adapt(kind, pin, edits):
    src = Path(kind + "_m25.py").read_bytes()
    if sha256(src).hexdigest() != pin:
        raise ValueError(kind)
    s = src.decode().replace("M25", "M26")
    for before, after in [("pack_m25", "pack_m26"), ("ram04-m25.img", "ram04-m26.img"), *edits]:
        if s.count(before) != 1:
            raise ValueError(before)
        s = s.replace(before, after)
    dest = Path(kind + "_m26.py")
    compile(s, dest, "exec")
    with dest.open("x") as f:
        f.write(s)


adapt("entry", "69b49187823ee18cc3043ef19d323c232f0c6a7b685ca22a78ba7426865b3a54", [
    ('"ram04-m24.img", "board25.fat"', '"ram04-m25.img", "board26.fat"'),
])
adapt("handoff", "e641eb5528f527bf6ebdd35ffd05026400cea22405cb5281e1922bbbaffbb1ac", [
    ("from compress25 import", "from compress26 import"),
    ("0x1c80954", "0x1c80a74"),
    ("0x1d59440", "0x1d597b0"),
    ('    original = mode == "original"', '''    original = mode == "original"
    checked_clear = False
    expect_xbc, expect_extra = 0, 0'''),
    ("        if CMD in messages or PANIC in messages:", '''        if not checked_clear and b"M26 XBC=" in messages:
            command(vm, "stop")
            b = snapshot(pa + 0x1d59040, 1072, True)
            require(b[:192] == raw and b[192:] == bytes(880), "diagnostic copy not cleared")
            print("private report cleared while first 192 bytes remain")
            checked_clear = True
            command(vm, "cont")
        if CMD in messages or PANIC in messages:'''),
    ("    for msg in expected:", '''    if not original:
        require(checked_clear, "missing clear check")
        expected.append(f"M26 XBC={expect_xbc:05x} cmdextra={expect_extra:02x}")
    for msg in expected:'''),
])
