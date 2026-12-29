# SPDX-License-Identifier: MIT
"""Derive independent entry, package and QEMU harnesses from frozen #M35."""
from hashlib import sha256
from pathlib import Path


def read(file, pin):
    data=Path(file).read_bytes()
    if sha256(data).hexdigest()!=pin:
        raise ValueError(file)
    return data.decode()


def save(file, data):
    compile(data, file, "exec")
    with Path(file).open("x") as f:
        f.write(data)
    return sha256(data.encode()).hexdigest()


def one(src, old, new):
    if src.count(old)!=1:
        raise ValueError(old)
    return src.replace(old,new)

if not (Path("/.dockerenv").is_file() and Path.cwd().name=="lab" and
        Path.cwd().parent.name.startswith("bundle-m36.") and Path("/tmp") in Path.cwd().parents):
    raise ValueError("isolated lab required")
p=read("pack35.py","60a5310486aacfb2392d3e2a1336938da3d916997875a4e86e5641c5db3194c0")
p=p.replace("#M35","#M36").replace("#M34","#M35").replace("pack34","pack35")
p=p.replace("ram04-m35.img","ram04-m36.img").replace("ram04-m34.img","ram04-m35.img").replace("board35.fat","board36.fat")
p=p[:p.index("REPORT =")] + '''REPORT = 0x3522200
TRIAL = "6f454f973fd8aa03fbfb62cf9bae89e01fef059a40acef24d8d8ce3618b0cb80"
DISK = "275855ed9fcf81285d3ccc8c1d8dd01da3fa2f8ab7f2e84e1dba2b32aa5e0ac5"
APPS = {
    "board": (55561728, "9470cc24432739960727210574017bc523febe0dfaa76dc10de03c80d6d3e8ce"),
    "el1": (55547392, "e0e78a757f31a78fa01ef49b288788de74b80201d5cb6b80106f3d8490835bf8"),
    "el2": (55547392, "d918723fe99a652ce56362d6c3b0c926086127dbc71980d29176bc34cbefd476"),
}


''' + p[p.index("def disk_for"):]
save("pack36.py",p)
e=read("entry_m35.py","2a42de2dcb610461aa596ecf17b18398be7a0e3324658876f6ee502073071fd0")
save("entry_m36.py",e.replace("pack35","pack36").replace("ram04-m35.img","ram04-m36.img")
     .replace("ram04-m34.img","ram04-m35.img").replace("board35.fat","board36.fat"))
old="b48100cc0c130fc857a749dc3b2d8c5b176df0945dc41fe07baca62bd62ffd25"
s=read("handoff_m35.py",old)
s=s.replace("M35","M36").replace("pack35","pack36").replace("compress35","compress36").replace("ram04-m35","ram04-m36")
s=one(s,"72e861021a99a77858f5da3989ae37966ed1caaa34f462a7846ad46f70ca1f2d",
      "7a0b3233f0eb4db870db1362cff54f300e1eb122a569be1144c47a133a184192")
s=one(s,'            require(not view34[2] or (view34[2]==255 and info35[3]==63 and view34[1]==255), "target")',
'''            info36 = struct.unpack("<4Q",snapshot(pa+0x1d58040+159*8,32,True))
            print("board", *(hex(x) for x in info36),flush=True)
            require(not view34[2] or (view34[2]==255 and info35[3]&61==61 and view34[1]==255 and
                    info36[0]==0x0f007f7f and info36[3]==127), "target")''')
s=one(s,'        expected.append(f"M36 platform=', '''        expected.append(f"M36 ids={info36[0]:016x} widths={info36[1]:016x} attr={info36[2]:016x} stage={info36[3]:016x}")
        expected.append(f"M36 platform=''')
pin=save("handoff_m36.py",s)
for name,digest in [("blocked","67fda651092685449d8326bf57ff03e2fdc191b2055876633ae8a52101f1f73b"),
                    ("mixed","a69411916c1f20f70a4e24a576a373c183d684e7cc4a65e913428faf41170a83")]:
    b=read(name+"35.py",digest).replace("handoff_m35.py","handoff_m36.py").replace("M35 ","M36 ")
    b=one(b,old,pin)
    save(name+"36.py",b)
