# SPDX-License-Identifier: MIT
"""Derive independent entry, package and QEMU harnesses from frozen #M33."""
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
        Path.cwd().parent.name.startswith("bundle-m34.") and Path("/tmp") in Path.cwd().parents):
    raise ValueError("isolated lab required")
p=read("pack33.py","1a876b740874b2f10cbb03138357a1bb6fbda30e5d660b1140b3a438c6dbeb74")
p=p.replace("#M33","#M34").replace("#M32","#M33").replace("pack32","pack33")
p=p.replace("ram04-m33.img","ram04-m34.img").replace("ram04-m32.img","ram04-m33.img").replace("board33.fat","board34.fat")
p=p[:p.index("REPORT =")] + '''REPORT = 0x34aea00
TRIAL = "103ba1e41e2e84f9c47a4c780f218304685b656f46c1af56926f37f76069af53"
DISK = "a7e460a44d6f2ac2db421f21e10446065cfac7fe8242ca3b5e9951a3ef29f595"
APPS = {
    "board": (55088640, "ea0bbc80a4bc1e0260d5fa4fa5e8a8eb29c45e53baeb11714191e6a3f0b28415"),
    "el1": (55074304, "43b4ef8462c5bf67bed319d4988754789ef9ee6bd9e295c3db18f923769f3ece"),
    "el2": (55074304, "ed84120b98092d12b83817dc875e7abe4d03fef90808b40cf8315d79e89b6742"),
}


''' + p[p.index("def disk_for"):]
save("pack34.py",p)
e=read("entry_m33.py","962c11805afd366299731c0012620e9c481d9a5637897eb68fccb22161650ee8")
save("entry_m34.py",e.replace("pack33","pack34").replace("ram04-m33.img","ram04-m34.img")
     .replace("ram04-m32.img","ram04-m33.img").replace("board33.fat","board34.fat"))
s=read("handoff_m33.py","b5a47ef9a5efaf032072e1915175c082496fe0b272675da17cd115e45432e037")
s=s.replace("M33","M34").replace("pack33","pack34").replace("compress33","compress34").replace("ram04-m33","ram04-m34")
s=one(s,"7425397ed1d838d64bb228efd86927c0720dffebd6a21698644567eaa125d4b6",
      "92b84cc6bd8934c1e5250da85c2d1ee170349edb609eaf1d0e3b26bd247f13e5")
s=one(s,'            print("combined",','''            view34 = struct.unpack("<3Q",snapshot(pa+0x1d58040+152*8,24,True))
            print("screen", *(hex(x) for x in view34),flush=True)
            require((probe==0x7fffff and view34[0]>>8==7) or
                    (probe!=0x7fffff and not any(view34)), "GOP ownership")
            require(not view34[2] or view34==(2047,255,255), "unexpected target")
            print("combined",''')
s=one(s,'        expected.append(f"M34 check=', '''        expected.append(f"M34 screen={view34[0]:016x} policy={view34[1]:016x} target={view34[2]:016x}")
        expected.append(f"M34 check=''')
pin=save("handoff_m34.py",s)
for name,digest in [("blocked","eec903427ba7bf568e72dfa275278c881a479f2c01f32591121119020a4ebca1"),
                    ("mixed","826e11acf04262d19052daa160267dfb6f50cedb2c977512142f5bbf9783fb98")]:
    b=read(name+"33.py",digest).replace("handoff_m33.py","handoff_m34.py").replace("M33 ","M34 ")
    b=one(b,"b5a47ef9a5efaf032072e1915175c082496fe0b272675da17cd115e45432e037",pin)
    save(name+"34.py",b.replace("max_workers=4","max_workers=3"))
