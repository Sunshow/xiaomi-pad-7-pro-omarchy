# SPDX-License-Identifier: MIT
"""Prepare the real #M30 entry tests from the pinned synthetic #M29 harness."""
from hashlib import sha256
from pathlib import Path

src = Path("entry_m29.py").read_bytes()
if sha256(src).hexdigest() != "37e9b8fa2dcf7976d280132126cda6a5b9884a0cbe39713c5c4d0b1db5cbff2b":
    raise ValueError("entry fixture")
s = src.decode()
for old, new in [("from pack29 import", "from pack30 import"),
                 ("ram04-m28.img", "ram04-m29.img"),
                 ("board29.fat", "board30.fat")]:
    if s.count(old) != 1:
        raise ValueError(old)
    s = s.replace(old, new)
old = 'data = checked(Path("ram04-m29.img").read_bytes(), SIZE, TRIAL)'
if s.count(old) != 1:
    raise ValueError(old)
s = s.replace(old, 'data = checked(Path("ram04-m30.img").read_bytes(), SIZE, TRIAL)')
compile(s, "entry_m30.py", "exec")
with Path("entry_m30.py").open("x") as out:
    out.write(s)
