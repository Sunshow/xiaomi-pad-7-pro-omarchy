# SPDX-License-Identifier: MIT
"""Derive independent entry, package and QEMU harnesses from frozen #M34."""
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
        Path.cwd().parent.name.startswith("bundle-m35.") and Path("/tmp") in Path.cwd().parents):
    raise ValueError("isolated lab required")
p=read("pack34.py","4bd9d3507296cd9bc60f845dbb0e5d1f9847a45a0e63f170ea61abe3f2bbb32a")
p=p.replace("#M34","#M35").replace("#M33","#M34").replace("pack33","pack34")
p=p.replace("ram04-m34.img","ram04-m35.img").replace("ram04-m33.img","ram04-m34.img").replace("board34.fat","board35.fat")
p=p[:p.index("REPORT =")] + '''REPORT = 0x34af200
TRIAL = "aecf134f095f6beb57656abf1257cb01e183bfb9237e0fb2f063065ad9a087fa"
DISK = "5be1650836e73367580c4629842a284676ecedc9977787cd822f254be0ee41ee"
APPS = {
    "board": (55090688, "4c75bda3dd0a649d8a4ff45f9479a1917bdcf7c8aecd9a07d88cee58cad6c983"),
    "el1": (55076352, "4275a91ae36bcce344c52e969f51f3a0bf9d7a9e172e7598b8ee05fa8af12ebc"),
    "el2": (55076352, "776fd61452b4a23a36a0d4b0626bbf3784acbd3f05ef63d32064956d9c86cc57"),
}


''' + p[p.index("def disk_for"):]
save("pack35.py",p)
e=read("entry_m34.py","aaa10c7c602cd6207502f59fa6a79cab5a7d549fec8f282173ccac58fb300892")
save("entry_m35.py",e.replace("pack34","pack35").replace("ram04-m34.img","ram04-m35.img")
     .replace("ram04-m33.img","ram04-m34.img").replace("board34.fat","board35.fat"))
old="ad62593e810209256f15a2889720e14d41c9a0a67686bdd5f9119e1fb6d5c817"
s=read("handoff_m34.py",old)
s=s.replace("M34","M35").replace("pack34","pack35").replace("compress34","compress35").replace("ram04-m34","ram04-m35")
s=one(s,"92b84cc6bd8934c1e5250da85c2d1ee170349edb609eaf1d0e3b26bd247f13e5",
      "72e861021a99a77858f5da3989ae37966ed1caaa34f462a7846ad46f70ca1f2d")
s=one(s,'            require(not view34[2] or view34==(2047,255,255), "unexpected target")',
'''            info35 = struct.unpack("<4Q",snapshot(pa+0x1d58040+155*8,32,True))
            print("coverage", *(hex(x) for x in info35),flush=True)
            require((probe==0x7fffff and info35[2]&1) or
                    (probe!=0x7fffff and not any(info35)), "unexpected inspect")
            require(not view34[2] or (view34[2]==255 and info35[3]==63 and view34[1]==255), "target")''')
s=one(s,'        expected.append(f"M35 screen=', '''        expected.append(f"M35 platform={info35[0]:016x} coverage={info35[1]:016x} efi_view={info35[2]:016x} plan={info35[3]:016x}")
        expected.append(f"M35 screen=''')
pin=save("handoff_m35.py",s)
for name,digest in [("blocked","14b0b0678da105eaea0b239ededd334c298385d35d32c0376400090e3d0b889f"),
                    ("mixed","a729a7741d1aef8a3a9a1cac2b1c7b33902c51ce27262200ae3d2a17c5d00f6b")]:
    b=read(name+"34.py",digest).replace("handoff_m34.py","handoff_m35.py").replace("M34 ","M35 ")
    b=one(b,old,pin)
    save(name+"35.py",b.replace("max_workers=3","max_workers=2"))
