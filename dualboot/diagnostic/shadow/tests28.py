# SPDX-License-Identifier: MIT
"""Prepare the real #M28 entry tests from the pinned synthetic #M27 harness."""
from hashlib import sha256
from pathlib import Path

src = Path("entry_m27.py").read_bytes()
if sha256(src).hexdigest() != "359c0c24a7fbd30cab2ae12675f871032d30891970b7d2967d378d7cfd941a09":
    raise ValueError("entry fixture")
s = src.decode()
for old, new in [("from pack_m27 import", "from pack28 import"),
                 ("ram04-m27.img", "ram04-m28.img"), ("board27.fat", "board28.fat")]:
    if s.count(old) != 1:
        raise ValueError(old)
    s = s.replace(old, new)
compile(s, "entry_m28.py", "exec")
with Path("entry_m28.py").open("x") as out:
    out.write(s)
