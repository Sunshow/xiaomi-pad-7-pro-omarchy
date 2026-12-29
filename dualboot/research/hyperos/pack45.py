# SPDX-License-Identifier: MIT
"""Recreate the pinned FAT disks and a RAM-only image in the isolated lab."""
import re,sys
from pathlib import Path
from hashlib import sha256
sys.path.insert(0,str(Path(__file__).resolve().parent))
from menu45 import safe, check, source, change, emit

safe()
mode,=sys.argv[1:]
check(mode in ("estimate","pack"),"mode")
disk=source("lab/disk43.py","cb7fb61aab3314bfc070ff0d6ad897dae1863ce080d086133bac3566f4226617")
est=source("lab/estimate.py","697d6a934bb6083ed6984c73b58ee7ccbe34a29f2df3ceb4dbfa17123df665e4")
for a,b in [
    ("57713152","55117312"),("57698816","55102976"),("0x3709eb0","0x34902b0"),
    ("ad8eab9bdb1e1d908b27b1a2ae3718e368a9be29977456b08dd3e64fa1cd8d1b",
     "76fa3168e78eabf25a37d29141483da8064911bee13b2255cde429785477fea7"),
    ("46819ba163ef6ac893c652bd1abd358f9c39fac0170e71ebe5166791c4be5b93",
     "2a9206b50c993872466f46091b19103d49dac644e4c7be4df3a16aef20a0fd39"),
    ("aaa84b54d2054a74b607c3551be11f21b9eb2e513616c0f4deb97049c7b9ab92",
     "715cca516211d69c43bc1a65b445b9cd46f5d2fd9a3a34e06ad108ac90e0ecf6"),
    ("cbecb8fedfb94d45b06ba550f9a79a2529c45e7a15c3b59530659433ddedbb60",
     "ded271fbe951baadd19ee272b36bddb2a38aa062ec9e0aa74dfa4ea8dcebf07d")]:
    est=change(est,a,b)
est=est.replace("app43-","app45-").replace("ram43.toml","ram45.toml")
if mode=="estimate":
    emit("lab/estimate45.py",est)
else:
    summary=Path("estimate.log").read_text()
    text=est.split("\nfor name in TARGETS:")[0]+disk[disk.index("\nif __name__"):]
    for k,v in [("RAM_PIN","RAM"),("BOARD_PIN","tablet"),("VIRT_PIN","machine")]:
        h,=re.findall("^"+v+" ([0-9a-f]{64})$",summary,re.M)
        text=change(text,k,h)
    text=change(text,"bundle-m44.","bundle-m45.").replace("43.fat","45.fat").replace("ram43.img","ram45.img")
    emit("lab/disk45.py",text)
    entry=source("lab/entry43.py","3b2ef37d9cbf7561d12b3e4aed70edf2738f1b69f87ca68446b56c8d79ef4a36")
    for a,b in [("disk43","disk45"),("entry43.report","entry45.report"),
                ("tablet43.fat","tablet45.fat"),("ram43.img","ram45.img")]:
        entry=entry.replace(a,b)
    emit("lab/entry45.py",entry)
    model=source("lab/model44.py","6a8d8e65b1bcabe36f375c401429e318a1c33fa4cf8f23875372b289a03e9dc0")
    model=change(model,"1ddde5cebc2f686001731c830c23439901768cdfdb22b96c3223054a5d176b27",
                 "2cf852197b2a9ff8a59478459b015541937ff325678fa34098cfc70f75f0c6f3")
    emit("lab/model45.py",model.replace("disk43","disk45").replace("bundle-m44.","bundle-m45."))
