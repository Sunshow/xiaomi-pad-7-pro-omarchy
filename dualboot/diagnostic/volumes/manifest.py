# SPDX-License-Identifier: MIT
"""Materialize only in the isolated workspace. Never publish generated inputs."""
import json,struct,sys,hashlib,zlib
from pathlib import Path
root=Path.cwd()
if not (root.name=="probe" and root.parent.name.startswith("bundle-m40.") and
        Path("/tmp") in root.parents and Path("/.dockerenv").is_file()):
    raise SystemExit("private lab only")
def verify(b,why):
    if not b:raise ValueError(why)
def fixed(p,digest):
    path=Path(p)
    data=path.read_bytes()
    verify(not path.is_symlink() and hashlib.sha256(data).hexdigest()==digest,p)
    return data
fixed("geometry.py","094853033cb6b75204106eb2a5e9ee0b2a517a70b1cd0c39d7ba350f3f089878")
fixed("metadata.py","7f1de30fdc71ffde6430001369425b452f4650245ebd2604e42d122757b30781")
sys.path.insert(0,str(root))
from geometry import parse
from metadata import fixtures
lp=fixed("lp.bin","615d12f0942455a9ac491085c7172edf79775484fc4719d3d35c400821e039be")
original=json.loads(fixed("super.json","12fa9019b5b0efbf94ffa208d14f243be41500d3eb5eaff99ac5ea929207c11b"))
def sha(b):return hashlib.sha256(b).digest()
def checksum(b,k):return b[k:k+32]==sha(b[:k]+bytes(32)+b[k+32:])
def members(data):
    verify(len(data)==401408 and data[:4096]==data[4096:8192] and
           data[8192:204800]==data[204800:],"primary / backup")
    verify(struct.unpack_from("<II",data)==(0x616c4467,52) and checksum(data[:52],8)
           and struct.unpack_from("<III",data,40)==(65536,3,4096),"geometry")
    for slot,prior in enumerate(original):
        raw=data[8192+65536*slot:8192+65536*(slot+1)]
        length=struct.unpack_from("<I",raw,44)[0]
        desc=raw[256:256+length]
        verify(struct.unpack_from("<IHHI",raw)==(0x414c5030,10,2,256) and 0<length<=65280 and
               checksum(raw[:256],12) and sha(desc)==raw[48:80] and
               struct.unpack_from("<I",raw,128)==(1,),"header")
        cursor=0
        tables=[]
        for i,width in enumerate((52,24,48,64)):
            off,n,w=struct.unpack_from("<III",raw,80+12*i)
            verify(off==cursor and w==width and off+n*w<=length,"table range")
            cursor+=n*w
            tables.append([desc[x:x+w] for x in range(off,cursor,w)])
        parts,exts,groups,devices=tables
        verify(cursor==length and len(devices)==1 and len(groups)>0,"tables")
        parent=devices[0]
        verify(parent[24:60].rstrip(b"\0")==b"super" and
               struct.unpack_from("<Q",parent,16)==(11274289152,) and
               struct.unpack_from("<Q",parent)==(2048,),"parent")
        seen=set()
        for row in parts:
            name=row[:36].rstrip(b"\0").decode("ascii")
            flags,start,n,group=struct.unpack_from("<4I",row,36)
            verify(name not in seen and name in prior and group<len(groups) and
                   flags==prior[name]["flags"] and start+n<=len(exts),"partition")
            seen.add(name)
            spans=[]
            for x in exts[start:start+n]:
                size,kind,offset,dev=struct.unpack("<QIQI",x)
                verify(dev==kind==0 and size and offset>=2048 and offset+size<=22020096,"extent")
                spans.append([offset*512,size*512])
            verify(spans==prior[name]["extents"] and sum(s for _,s in spans)==prior[name]["bytes"],"layout")
        verify(seen==set(prior),"coverage")
    return True
verify(len(original)==3 and members(lp),"LP")
for off in (0,4096,8192,73728,139264,204800,270336,335872):
    bad=bytearray(lp)
    bad[off]^=1
    try:members(bad)
    except ValueError:pass
    else:raise ValueError("accepted damaged LP")
print("PASS two copies of geometry and all 3 LP slots, 8 damaged copies rejected")
names={"system","system_ext","product","vendor","odm","vendor_dlkm","system_dlkm","mi_ext"}
text="META 0\n"
rows=[]
for name,p in sorted(original[0].items()):
    line="TABLE "+name
    if name.endswith("-cow"):
        text+=line+" 0\n"
        continue
    line+=" 1"
    start=0
    for at,count in p["extents"]:
        line+=f" {start//512} {count//512} {at//512}"
        start+=count
    text+=line+"\n"
plan=parse(text+"END\n",original[0],names)
for name,parts in plan.items():
    s=",".join("{"+",".join(map(str,row))+"}" for row in parts)
    rows.append('{"'+name+'",'+str(len(parts))+',{'+s+'}}')
header="constexpr Partition plan[]={\n"+",\n".join(rows)+"\n};\n"
verify(header.encode()==fixed("linear-plan.h","0868e9799c4c8100fef7be0f122dfab6b94ef4f1640de20665b7db795fdc428c"),"AOSP plan")
pages,names=fixtures(plan)
def literal(data):return "{"+",".join(map(str,data))+"}"
header+="constexpr unsigned char reference_lp[]="+literal(zlib.compress(lp,9))+";\n"
header+="constexpr unsigned char root_names[8][2048]={\n"
for n in plan:
    verify(0<len(names[n])<2048,"name list")
    header+=literal(names[n])+",\n"
header+="};\nconstexpr size_t root_sizes[]={"+",".join(str(len(names[n])) for n in plan)+"};\n"
with open("manifest.h","x") as f:f.write(header)
print("PASS AOSP slot 0 plan: 8 read-only EROFS, 15 segments, 2 COW excluded, 103 names")
