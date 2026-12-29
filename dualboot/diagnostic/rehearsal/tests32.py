# SPDX-License-Identifier: MIT
"""Prepare the real #M32 entry tests from the pinned synthetic #M31 harness."""
from hashlib import sha256
from pathlib import Path

src = Path("entry_m31.py").read_bytes()
if sha256(src).hexdigest() != "787191c48fbeeb74d145a67defcd0a6f76f6720bc9f4184daf765c4fd2bd856f":
    raise ValueError("entry fixture")
s = src.decode()
for old, new in [("from pack31 import", "from pack32 import"),
                 ("ram04-m30.img", "ram04-m31.img"),
                 ("board31.fat", "board32.fat")]:
    if s.count(old) != 1:
        raise ValueError(old)
    s = s.replace(old, new)
old = 'data = checked(Path("ram04-m31.img").read_bytes(), SIZE, TRIAL)'
if s.count(old) != 1:
    raise ValueError(old)
s = s.replace(old, 'data = checked(Path("ram04-m32.img").read_bytes(), SIZE, TRIAL)')
compile(s, "entry_m32.py", "exec")
with Path("entry_m32.py").open("x") as out:
    out.write(s)
