# SPDX-License-Identifier: MIT
"""Prepare private, fixed read ranges only after checking the captured signed images."""
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).absolute().parent))
from volumes import check, isolated, read
from audit import run

NAMES={"odm","product","system","system_dlkm","system_ext","vendor","vendor_dlkm","mi_ext"}

def coverage():
    isolated()
    run()
    import avbtool as avb
    api=avb.Avb()
    slots=json.loads(read("super.json","12fa9019b5b0efbf94ffa208d14f243be41500d3eb5eaff99ac5ea929207c11b"))
    out={}
    for filename in ("vbmeta_a","vbmeta_system_a"):
        image=avb.ImageHandler("verified/"+filename+".img",read_only=True)
        for d in api._parse_image(image)[2]:
            if not isinstance(d,avb.AvbHashtreeDescriptor):
                continue
            name=d.partition_name
            check(name in NAMES and name not in out,name)
            part=slots[0][name+"_a"]
            check(part["format"]=="EROFS" and part["flags"]==5 and d.image_size==part["fsbytes"]
                  and d.dm_verity_version==1 and d.tree_offset==d.image_size
                  and d.data_block_size==d.hash_block_size==4096 and d.hash_algorithm=="sha256"
                  and len(d.root_digest)==32 and 0<len(d.salt)<=64 and d.fec_offset==d.tree_offset+d.tree_size
                  and d.fec_offset+d.fec_size<=part["bytes"],"descriptor bounds")
            out[name]=dict(extents=part["extents"],length=d.image_size,tree=d.tree_size,
                           salt=d.salt.hex(),root=d.root_digest.hex())
    check(set(out)==NAMES,"expected eight system images")
    for index,table in enumerate(slots[:2]):
        for key,part in table.items():
            if not key.endswith("-cow"):
                continue
            overlap=0
            for record in out.values():
                for start,count in record["extents"]:
                    for pos,length in part["extents"]:
                        overlap+=max(0,min(start+count,pos+length)-max(start,pos))
            print("COW",index,key,overlap)
            check(overlap == (104030208 if key=="odm_b-cow" else 0),"unrecognized overlap")
    with Path("coverage.json").open("x") as f:
        json.dump(out,f,sort_keys=True,separators=(",",":"))
    print("PLAN",len(out),sum(len(r["extents"]) for r in out.values()),
          sum(r["length"] for r in out.values()),sum(r["tree"] for r in out.values()))

if __name__=="__main__":
    coverage()
