# SPDX-License-Identifier: MIT
"""Derive independent entry, package and QEMU harnesses from frozen #M32."""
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
        Path.cwd().parent.name.startswith("bundle-m33.") and Path("/tmp") in Path.cwd().parents):
    raise ValueError("isolated lab required")
p=read("pack32.py","dd9fab822f4d2436f6615fcb38321b11b7ee84361e678e2313c368ee13452987")
p=p.replace("#M32","#M33").replace("#M31","#M32").replace("pack31","pack32")
p=p.replace("ram04-m32.img","ram04-m33.img").replace("ram04-m31.img","ram04-m32.img").replace("board32.fat","board33.fat")
p=p[:p.index("REPORT =")] + '''REPORT = 0x34ada00
TRIAL = "e7efed4e32450ca11e0fc6ede9f5405fda6f45609a2620676ba4d0c7e96aea9b"
DISK = "3020e26f04f83bdda6328f92f033e2949f202b082eb234569ae612f016519446"
APPS = {
    "board": (55084544, "084ecfc337580d8c4790babff716d24c9eebf41ba6b77e2ce14a96e9d082d5a3"),
    "el1": (55069696, "c0bac2f1ba93552dd2f92f003a675a6c1ac7db83ade719f9a81d4360739617fa"),
    "el2": (55069696, "7ff52875fb4ec50a90f51fa515688601a8c0c0337ec70e5cc88d1ae4c2e18e08"),
}


''' + p[p.index("def disk_for"):]
save("pack33.py",p)
e=read("entry_m32.py","bb3e50fa0b8781d3074ed4f526bf69a3fc4ffb3d1112cc047ba7a5749cc295fa")
save("entry_m33.py",e.replace("pack32","pack33").replace("ram04-m32.img","ram04-m33.img")
     .replace("ram04-m31.img","ram04-m32.img").replace("board32.fat","board33.fat"))
s=read("handoff_m32.py","f5bc84874b9fb576a238e797895e2aa608f6206bafda41d624d76da1ca6ca888")
s=s.replace("M32","M33").replace("pack32","pack33").replace("compress32","compress33").replace("ram04-m32","ram04-m33")
s=one(s,"2aed40bcfc48b0152c6fccde2e55f8a37ced89cb76adb47a54626453a84a452d",
      "7425397ed1d838d64bb228efd86927c0720dffebd6a21698644567eaa125d4b6")
s=one(s,'            print("rehearsal",','''            triple = struct.unpack("<3Q",snapshot(pa+0x1d58040+149*8,24,True))
            print("combined", *(hex(x) for x in triple),flush=True)
            require(not triple[2] & ~2047 and (probe==0x7fffff or not any(triple)), "impossible copy")
            if triple[2] & 64:
                require(triple==(2047,7,2047), "private comparison")
            print("rehearsal",''')
s=one(s,'        expected.append(f"M33 guard=', '''        expected.append(f"M33 check={triple[0]:016x} args={triple[1]:016x} copy={triple[2]:016x}")
        expected.append(f"M33 guard=''')
pin=save("handoff_m33.py",s)
b=read("blocked32.py","67ef92df91b36dd7f07d8c9221b041c3f5cd20167ac865e8431922d1d3d731e6")
save("blocked33.py",b.replace("handoff_m32.py","handoff_m33.py").replace(
    "f5bc84874b9fb576a238e797895e2aa608f6206bafda41d624d76da1ca6ca888",pin))
