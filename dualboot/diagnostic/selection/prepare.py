# SPDX-License-Identifier: MIT
"""Generate the two-phase consumer using only the audited transition inputs."""
from pathlib import Path
from hashlib import sha256
import json

def read(name,pin):
    p=Path(name)
    if not p.is_file() or p.is_symlink() or sha256(p.read_bytes()).hexdigest()!=pin:
        raise ValueError(name)
    return p.read_text()

def emit(name,data):
    with Path(name).open("x") as f:
        f.write(data)
    print(name,sha256(data.encode()).hexdigest())

def sub(text,a,b):
    if text.count(a)!=1: raise ValueError(a)
    return text.replace(a,b)

def check():
    p=Path.cwd()
    if not (p.name=="probe" and Path("/tmp") in p.parents and p.parent.name.startswith("bundle-m42.")
            and Path("/.dockerenv").is_file() and __debug__):
        raise ValueError("isolated build only")

def build():
    check()
    src=read("stage.cc","698f405073c62bb84be94af672629b2d55bc72780621461a394f7587f0eb5a48")
    read("vendor.inc","e726276429d27ca092cd533104f4766f5a3ed519baa351a25435c4c47b68b260")
    src=src[:src.index("// Exclusively linked to the diskless")]
    src=src[:src.index('    else if (name == "/fixture/slot_suffix"')]+src[src.index("    else return false;",src.index('    else if (name == "/fixture/slot_suffix"')):]
    src=sub(src,'"/lab-dt"','"/sys/firmware/devicetree/base/firmware/android"')
    src=sub(src,'"/fixture/"','"/sys/firmware/devicetree/base/firmware/android/"')
    src=sub(src,"Linked only in the QEMU test.","Reference reader.")
    src=sub(src,"Test PID 1. Only targets the synthetic files in the isolated QEMU image.","Read already checked kernel inputs.")
    if '"/fixture' in src or 'lab-' in src:raise ValueError("fixture")
    emit("reference.inc",src)
    manifest=read("../programs.sha256","434bea0d06faee63249c225e356f8000d879cdf8ee151c45edf51aa6dce1f2ce")
    early="c869b5b794f0cd1bb907a2798919a50a1ccb5b5e31e112b486ae548ee4c8c15f"
    read("first-stage.fstab",early)
    rows=['constexpr File early_table={"fstab.qcom",12215,"'+early+'"};']
    for name in ("vendor","system"):
        rows+=["constexpr File "+name+"_files[]={"]
        n=0
        for line in manifest.splitlines():
            digest, filename=line.split()
            p=Path("../files")/filename
            if p.is_symlink() or sha256(p.read_bytes()).hexdigest()!=digest:raise ValueError(p)
            if filename.startswith("system__")!=(name=="system"):continue
            path=filename.removeprefix("system__").replace("__","/")
            rows+=['{%s,%d,"%s"},'%(json.dumps(path),p.stat().st_size,digest)]
            n+=1
        if n!=6:raise ValueError("count")
        rows+=["};"]
    emit("files.inc","\n".join(rows)+"\n")
    heads=read("firmware.txt","3165b728421d1a293cbf130caf5a3a8b00686983318206e23e7799841de54f8d")
    rows=[]
    for line in heads.splitlines():
        label,id,start,length,digest=line.split()
        rows+=['{"%s",%s,%s,%s,"%s"},'%(label,id,start,length,digest)]
    emit("heads.inc","\n".join(rows)+"\n")

if __name__=="__main__": build()
