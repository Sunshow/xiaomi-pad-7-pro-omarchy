# SPDX-License-Identifier: MIT
"""Prepare the real #M29 entry tests from the pinned synthetic #M28 harness."""
from hashlib import sha256
from pathlib import Path

src = Path("entry_m28.py").read_bytes()
if sha256(src).hexdigest() != "01fcff06d597f4f81c93b28e7b672bc476879ff551d07eb53cb9126fd7a6b412":
    raise ValueError("entry fixture")
s = src.decode()
for old, new in [("from pack28 import", "from pack29 import"),
                 ("ram04-m26.img", "ram04-m28.img"),
                 ("board28.fat", "board29.fat")]:
    if s.count(old) != 1:
        raise ValueError(old)
    s = s.replace(old, new)
old = 'data = checked(Path("ram04-m28.img").read_bytes(), SIZE, TRIAL)'
if s.count(old) != 1:
    raise ValueError(old)
s = s.replace(old, 'data = checked(Path("ram04-m29.img").read_bytes(), SIZE, TRIAL)')
compile(s, "entry_m29.py", "exec")
with Path("entry_m29.py").open("x") as out:
    out.write(s)
