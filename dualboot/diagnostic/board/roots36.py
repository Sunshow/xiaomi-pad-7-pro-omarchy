# SPDX-License-Identifier: MIT
"""Derive non-unique model constants from the exact stock overlay. No device I/O."""
from pathlib import Path
from hashlib import sha256
import runpy
import struct
import sys

root=Path(__file__).resolve().parents[3]
props=runpy.run_path(str(root/"dualboot/diagnostic/staging/references.py"))["properties"]
img=(root/"inputs/slot_b/dtbo_b.img").read_bytes()
if sha256(img).hexdigest()!="13318c09ac93d9596a9b6a7d45c0288b2d8b630a56676b19c89ebf32c27dcb6a":
    raise ValueError("backup")
n,off=struct.unpack_from(">II",img,32)
overlay=img[off:off+n]
if sha256(overlay).hexdigest()!="edee8d35951a8858f35c2fef7e0b20aae71a7a787a46a04be1817dd06840d513":
    raise ValueError("overlay")
table={}
for path,k,v in props(overlay):
    if path: continue
    if k in table: raise ValueError(k)
    table[k]=v
keys=("model","compatible","qcom,msm-id","qcom,board-id","xiaomi,miboard-id",
      "qcom,pmic-id-size","qcom,pmic-id")
if set(table)!=set(keys) or struct.unpack_from(">II",table[keys[2]])!=(642,65536):
    raise ValueError("platform")
with Path(sys.argv[1]).open("x") as f:
    print("// Local comparison data generated from the matching stock DTBO.",file=f)
    for i,k in enumerate(keys):
        print("static const uint8_t data%d[] = {%s};"%(i,",".join(map(str,table[k]))),file=f)
        print(k,len(table[k]))
    print("static const struct fact36 facts[] = {",file=f)
    for i,k in enumerate(keys):
        print('  {"%s", data%d, sizeof(data%d)},'%(k,i,i),file=f)
    print("};",file=f)
print("lengths",hex(sum(len(table[k])<<(8*i) for i,k in enumerate(keys))))
