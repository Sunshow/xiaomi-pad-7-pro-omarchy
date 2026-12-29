# SPDX-License-Identifier: MIT
"""Prepare only synthetic virtual read-only tests from a reviewed LP summary."""
import hashlib
import json
from pathlib import Path
import sys

def require(condition,why):
    if not condition:
        raise ValueError(why)

def pinned(name,digest):
    path=Path(name)
    require(path.is_file() and not path.is_symlink(),name)
    data=path.read_bytes()
    require(hashlib.sha256(data).hexdigest()==digest,name)
    return data

def isolated():
    here=Path.cwd()
    require(__debug__ and Path("/.dockerenv").is_file() and Path("/tmp") in here.parents
            and here.name=="linear" and here.parent.name.startswith("bundle-m37."),"offline lab only")

def parse(text,table,names):
    lines=text.splitlines()
    require(lines[0]=="META 0" and lines[-1]=="END","metadata")
    result={}
    seen=set()
    used=[]
    cow=[]
    for row in lines[1:-1]:
        tag,name,ro,*values=row.split()
        require(tag=="TABLE" and name in table and name not in seen,"unexpected entry")
        seen.add(name)
        part=table[name]
        if name.endswith("-cow"):
            require(ro=="0" and part["flags"]==0,"COW")
            cow.extend(part["extents"])
            continue
        require(name.endswith("_a") and name[:-2] in names and ro=="1" and part["flags"]==5
                and part["format"]=="EROFS" and 0<part["fsbytes"]<=part["bytes"],"not a read-only A system")
        cursor=0
        expected=[]
        for pos,size in part["extents"]:
            require(0<pos<pos+size<=11274289152 and pos%4096==size%4096==0 and size>=8192,"bounds")
            used.append((pos,pos+size))
            expected.extend([cursor//512,size//512,pos//512])
            cursor+=size
        require(expected==list(map(int,values)) and cursor==part["bytes"],"extent mismatch")
        result[name]=[expected[i:i+3] for i in range(0,len(expected),3)]
    require(seen==set(table) and set(result)=={n+"_a" for n in names} and len(used)==15,"coverage")
    ranges=sorted(used+[(p,p+n) for p,n in cow])
    require(len(cow)==2 and all(a[1]<=b[0] for a,b in zip(ranges,ranges[1:])),"overlap")
    return result

def geometry():
    isolated()
    pinned("replay.py","9408a090ecff22bcd5e395aa7c61430ec532388a016c4f5241666bd2c1fa5dc2")
    pinned("tables.cc","953c492a88d08ed90863a46ecb5a8e618e77438f4ebfa769d698d7bb338f6dbe")
    sys.path.insert(0,str(Path.cwd()))
    import replay
    src={name:pinned(name,replay.PINS[name]).decode() for name in
         ("super.json","first-stage.fstab","check_slot_consumers.py","utility.cpp",
          "fs_mgr_dm_linear.cpp","metadata_format.h")}
    tables=json.loads(src["super.json"])[:2]
    names=set()
    for line in src["first-stage.fstab"].splitlines():
        fields=line.partition("#")[0].split()
        if fields and fields[2]=="erofs" and "logical" in fields[4].split(","):
            require({"slotselect","first_stage_mount"}<=set(fields[4].split(",")) and fields[3]=="ro","fstab")
            names.add(fields[0])
    require(len(names)==8,"logical names")
    feed=[]
    for table in tables:
        feed.append(str(len(table)))
        for name,p in table.items():
            feed.append(f"{name} {p['flags']} {len(p['extents'])}")
            for pos,size in p["extents"]:
                feed.append(f"{pos//512} {size//512}")
    out=replay.program(replay.build(src),"\n".join(feed+["_a","_b"])+"\n")
    first,second=out.split("END\n")[:2]
    require(second.startswith("META 1\n") and out==first+"END\n"+second+"END\n","two LP records")
    first+="END\n"
    plan=parse(first,tables[0],names)
    for case,damaged in {
        "metadata":second+"END\n",
        "wrong slot":first.replace("vendor_a ","vendor_b "),
        "write bit":first.replace("vendor_a 1 ","vendor_a 0 "),
        "short":first.replace("TABLE system_a 1 0 ","TABLE system_a 1 1 "),
        "missing":first.replace(next(x+"\n" for x in first.splitlines() if x.startswith("TABLE odm_a ")),""),
        "duplicate":first.replace("END\n",first.splitlines()[1]+"\nEND\n"),
        "offset":first.replace(" 2048 ", " 2056 ",1)
    }.items():
        try:parse(damaged,tables[0],names)
        except ValueError:print("PASS rejected",case)
        else:raise ValueError("accepted "+case)
    print("PASS AOSP LP slot 0, 8 systems, 15 extents, 2 COW excluded")
    return plan

if __name__=="__main__":
    print(json.dumps(geometry()))
