# SPDX-License-Identifier: MIT
"""Build a new lab from known RAM/43 inputs without altering that lab."""
from pathlib import Path
import sys, re
from hashlib import sha256


def check(cond, msg):
    if not cond:
        raise ValueError(msg)


def source(name,pin):
    data=(Path("../inputs")/name).read_bytes()
    check(sha256(data).hexdigest()==pin,name)
    return data.decode().replace("bundle-m43.","bundle-m44.")


def save(name,text):
    with open(name,"x") as f:
        f.write(text)
    print(name,sha256(text.encode()).hexdigest())


def patch(text):
    for old,new in [
        ("57686016","57713152"),("57672192","57698816"),("0x3703400","0x3709eb0"),
        ("ec81313af5fdce05b7abfc1e39e979451af585a407058f6a1b59b644a0ead027",
         "ad8eab9bdb1e1d908b27b1a2ae3718e368a9be29977456b08dd3e64fa1cd8d1b"),
        ("0c1387d38297b52448e7dee89d03e8bfa954538d2dd2628f53f0095307b721b7",
         "46819ba163ef6ac893c652bd1abd358f9c39fac0170e71ebe5166791c4be5b93"),
        ("7a50aa71e4f188b5473b0848bdcbd0c9dcb057e4d77c1d266a69c70e9ce347fa",
         "cbecb8fedfb94d45b06ba550f9a79a2529c45e7a15c3b59530659433ddedbb60")]:
        check(text.count(old)==1,old)
        text=text.replace(old,new)
    return text


check(Path('/.dockerenv').is_file() and re.fullmatch(
      r'/tmp/m15-placement\.[A-Za-z0-9]+/bundle-m44\.[A-Za-z0-9]+/lab',str(Path.cwd())),"lab only")
mode,=sys.argv[1:]
if mode=="pre":
    save("estimate.py",patch(source("measure.py","3ecd437a15c496716935bcd16d16b9e2bb0964ff3b545f56d04271ec3687ba14")))
elif mode=="pack":
    values=Path("../estimate.log").read_text()
    text=Path("estimate.py").read_text().split("\nfor name in TARGETS:")[0]
    prev=source("disk43.py","688f7ef266e456297d3be092fd02e6a966a4413c9da3b9e7786097212edf2d0e")
    text+=prev[prev.index("\nif __name__"):]
    for k,v in [("RAM_PIN","RAM"),("BOARD_PIN","tablet"),("VIRT_PIN","machine")]:
        h,=re.findall("^"+v+" ([0-9a-f]{64})$",values,re.M)
        check(text.count(k)==1,k)
        text=text.replace(k,h)
    save("disk43.py",text)
    save("entry43.py",source("entry43.py","3b2ef37d9cbf7561d12b3e4aed70edf2738f1b69f87ca68446b56c8d79ef4a36"))
    model=source("model43.py","1a27f3c2aa4fe0dfdf9e769bf91a9ff214b8dbdee95fc4a71e723a2098fba6a0")
    model=model.replace("98d81d00b2d4f5053b8c7631468ff9a5ce64fd8dd32097cc069c981ea8605413",
                        "1ddde5cebc2f686001731c830c23439901768cdfdb22b96c3223054a5d176b27")
    position='require(len(orig)==22337604,"rd")'
    model=model.replace(position,position+'''
# Only a test input for virt, before the loader obtains the B copy.
raw=orig[-885:-20]
require(raw.count(b"androidboot.fixture0=1")==1,"fixture source")
raw=raw.replace(b"androidboot.fixture0=1",b"androidboot.verifiedbootstate=orange")
require(raw[864:-1].strip(b"\\n")==b"" and raw[-1:]==b"\\0","fixture pad")
raw=raw[:864]+bytes(1)
orig=orig[:-885]+raw+struct.pack("<II",865,sum(raw))+b"#BOOTCONFIG\\n"
''')
    save("model44.py",model)
elif mode=="tests":
    route=source("route43.py","4656edf114cadb0338f6d3f2c168f648a0a89d6e1234ddf230db82b8a692ea34")
    for old,name in [("7d5c8362f0b2c64d2344c3cf89261229371e638cb8d8c639f3b8eb5a5c55e4da","model43/panel.efi"),
                     ("9d80b60445106b28613e4368a917e93a980e6a36e5d16f12098d324a2cee583c","model43/source.rd")]:
        check(route.count(old)==1,"route")
        route=route.replace(old,sha256(Path(name).read_bytes()).hexdigest())
    route=route.replace('"bad-option","bad-archive"}','"bad-option","bad-archive","bad-signature","duplicate","no-orange"}')
    route=route.replace('if case=="profile":','''if case=="bad-signature":
    item=fixed("../src/signed.bin","a0f295b7deb5189fd12e6257eef3552d7b8751c4dc3afb41b1615465348ab9b3")
    require(disk.count(item)==1,"chain")
    disk=disk.replace(item,b"!"+item[1:])
if case in ("duplicate","no-orange"):
    raw=rd[-885:-20]
    if case=="duplicate":
        before=b"androidboot.fixture1=1"
        raw=raw.replace(before,b"androidboot.vbmeta.size=1")
        require(raw[864:-1]==b"\\n"*3,"pad")
        raw=raw[:864]+bytes(1)
    else:
        raw=raw.replace(b"=orange",b"=purple")
    require(raw!=rd[-885:-20] and len(raw)==865,"refusal input")
    rd=rd[:-885]+raw+struct.pack("<II",865,sum(raw))+b"#BOOTCONFIG\\n"
if case=="profile":''')
    route=route.replace('"bad-archive":"4305"', '"bad-archive":"4305","bad-signature":"432E","duplicate":"4329","no-orange":"4329"')
    route=route.replace('for text in ["Linux version 6.1.75-android14",','for text in ["Linux version 6.1.75-android14", "Load bootconfig: 1022 bytes",')
    save("route44.py",route)
else:
    raise ValueError("unknown phase")
