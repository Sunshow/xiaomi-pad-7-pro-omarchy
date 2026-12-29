# SPDX-License-Identifier: MIT
"""Reuse the #M34 private scratch trial without changing its frozen inputs."""
from hashlib import sha256
from pathlib import Path
# Restore the final blank line of the frozen lab source before checking it.
s=Path("display34.c").read_bytes()+b"\n"
if sha256(s).hexdigest()!="78955b35a75fb268512c7d21b26ffd7b87a79d68f50b30a004cf61ba955f2754":
    raise ValueError("display34.c")
s=s.decode()
for a,b in [
    ("void display34(", '#include "coverage35.h"\nvoid display35('),
    ("parts,word33 out[10]", "parts,word33 out[14]"),
    ("if (out[0]!=0xffff || out[6]!=2047 || out[7]!=255 || out[8]!=255) return;",
     "if (!survey35(dt,out)) return;")]:
    if s.count(a)!=1:
        raise ValueError(a)
    s=s.replace(a,b)
with Path("display35.c").open("x") as f:
    f.write(s)
