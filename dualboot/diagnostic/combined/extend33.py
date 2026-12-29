# SPDX-License-Identifier: MIT
"""Extend the #M32 QEMU fixture set with storage, copy and argument variants."""
from pathlib import Path
from hashlib import sha256

s=Path("mixed32.py").read_bytes()
if sha256(s).hexdigest()!="d8fbbad57bc4e290516aa886c38e92b76d3ed9cb33ee657179e736f6ea62eac8":
    raise ValueError("fixture")
s=s.decode().replace("M32","M33").replace("handoff_m32","handoff_m33").replace(
    "f5bc84874b9fb576a238e797895e2aa608f6206bafda41d624d76da1ca6ca888",
    "b5a47ef9a5efaf032072e1915175c082496fe0b272675da17cd115e45432e037")
s=s.replace("def run(label, data):",'''NEW33 = ("valid33","cmd33","repeat33","wrong33","inactive33","mixed33","stale33","empty33")
for name in NEW33:
    for table in (TAIL, CASES, VIEWS, EXPECTED, SURVEY):
        table[name] = table["full32"]
    SURVEY[name]=SURVEY[name].replace(" 00 0000000ac"," 03 0000000ac")
for case in ("cmd33","mixed33"):
    CASES[case]=(CASES["line"][0],CASES[case][1],0xc01,*CASES[case][3:])
    EXPECTED[case]=(1,3,*EXPECTED[case][2:])
CASES["repeat33"]=(FULL+" bootconfig",*CASES["repeat33"][1:])
CASES["empty33"]=(FULL+" --",*CASES["empty33"][1:-1],0x31)
SURVEY["stale33"]=SURVEY["stale33"].replace(" 03 0000000ac"," 13 0000000ac")
SURVEY["wrong33"]=SURVEY["wrong33"].replace(" 03 0000000ac"," 02 0000000ac")
PROFILES += NEW33

def run(label, data):''')
s=s.replace('    text = body(prefix, label)',r'''    text = body(prefix, label)
    if label in NEW33:
        src=text.rstrip(b"\0\n")
        addr={"wrong33":b"1d84000.bad","stale33":b"soc_a/1d84000.ufshc"}.get(label,b"1d84000.ufshc")
        src=src.replace(b"bootdevice=lab\n",b"bootdevice="+addr+b"\n")
        src=src.replace(b"boot_devices=lab-bus\n",b"boot_devices=soc/1d84000.ufshc\n")
        text=src.ljust(864,b"\n")+b"\0"''')
s=s.replace('mask = profile(tree, label)','mask = profile(tree, ("offline32" if label in ("inactive33","mixed33") else "full32") if label in NEW33 else label)')
s=s.replace('        if label == "narrow32":\n            expected', '''        if label in NEW33:
            expected[1]=0x7f7 if label in ("inactive33","mixed33") else 0x7ff
        if label == "narrow32":
            expected''')
# Compare independently predicted facts while QMP still owns the snapshot.
s=s.replace('        (root/"observe.py").write_text(s)', '''        if label in NEW33:
            srcmask={"wrong33":0x5ff,"stale33":0x5ff}.get(label,0x7ff)
            argmask={"cmd33":39,"mixed33":39,"repeat33":23,"empty33":71}.get(label,7)
            target=2047 if label=="valid33" else (31 if label in ("inactive33","mixed33") else 63)
            old='if triple[2] & 64:'
            s=swap(s,old,f'require(triple == {(srcmask,argmask,target)}, "independent observations")\\n            '+old)
        (root/"observe.py").write_text(s)''')
compile(s,"mixed33.py","exec")
with Path("mixed33.py").open("x") as f:
    f.write(s)
