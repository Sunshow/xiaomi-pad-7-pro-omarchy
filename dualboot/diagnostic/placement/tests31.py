# SPDX-License-Identifier: MIT
"""Prepare the real #M31 entry tests from the pinned synthetic #M30 harness."""
from hashlib import sha256
from pathlib import Path

src = Path("entry_m30.py").read_bytes()
if sha256(src).hexdigest() != "9a1a89bd3e596325ec305ba24bfa2105fc0bd6e0fa9a72058ce8c98dcea447fc":
    raise ValueError("entry fixture")
s = src.decode()
for old, new in [("from pack30 import", "from pack31 import"),
                 ("ram04-m29.img", "ram04-m30.img"),
                 ("board30.fat", "board31.fat")]:
    if s.count(old) != 1:
        raise ValueError(old)
    s = s.replace(old, new)
old = 'data = checked(Path("ram04-m30.img").read_bytes(), SIZE, TRIAL)'
if s.count(old) != 1:
    raise ValueError(old)
s = s.replace(old, 'data = checked(Path("ram04-m31.img").read_bytes(), SIZE, TRIAL)')
compile(s, "entry_m31.py", "exec")
with Path("entry_m31.py").open("x") as out:
    out.write(s)
