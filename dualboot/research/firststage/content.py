# SPDX-License-Identifier: MIT
"""Offline checks on previously supplied input. Device collection is excluded."""
import hashlib
import json
import os
from pathlib import Path
import stat
import time

BLOCK=4096
CAPACITY=11274289152
PIN="c9c4352952d14b0ab818598989d6592e8ef51fc1919cdd2937286a3cc357a205"
LAYOUT="615d12f0942455a9ac491085c7172edf79775484fc4719d3d35c400821e039be"

def verify(ok,why):
    if not ok:
        raise ValueError(why)

def manifest(data):
    verify(hashlib.sha256(data).hexdigest()==PIN,"unrecognized signed input list")
    table=json.loads(data)
    verify(set(table)=={"odm","product","system","system_dlkm","system_ext","vendor","vendor_dlkm","mi_ext"},
           "unexpected partition")
    spans=[]
    for entry in table.values():
        extents=entry["extents"]
        for pos,size in extents:
            verify(pos>=1048576 and size>0 and pos+size<=CAPACITY and not (pos%BLOCK or size%BLOCK),
                   "physical bounds")
            spans.append((pos,pos+size))
        verify(0<entry["length"]<entry["length"]+entry["tree"]<=sum(n for p,n in extents),
               "logical bounds")
    spans.sort()
    verify(len(spans)==15 and all(x[1]<=y[0] for x,y in zip(spans,spans[1:])),"overlap")
    return table

def window(read,extents,position,size):
    verify(position>=0 and size>0 and position%BLOCK==size%BLOCK==0,"unaligned read")
    chunks=[]
    for pos,length in extents:
        if position>=length:
            position-=length
            continue
        n=min(size,length-position)
        buf=read(n,pos+position)
        verify(len(buf)==n,"short read")
        chunks.append(buf)
        position=0
        size-=n
        if size==0:
            return b"".join(chunks)
    raise ValueError("end of partition")

def check_image(read,entry):
    # Validate each stored level against its authenticated parent before
    # using the embedded child digests. No computed digest is exported.
    salt=bytes.fromhex(entry["salt"])
    parent=bytes.fromhex(entry["root"])
    count=entry["length"]
    verify(count%BLOCK==0 and len(parent)==32 and len(salt)>0,"image geometry")
    levels=[(0,count)]
    total=0
    while count>BLOCK:
        count=((count//BLOCK+127)//128)*BLOCK
        total+=count
        levels.append((entry["length"]+entry["tree"]-total,count))
    verify(total==entry["tree"],"tree geometry")
    base=hashlib.sha256(salt)
    for off,length in reversed(levels):
        index=0
        level=[]
        for at in range(0,length,1024*1024):
            size=min(length-at,1024*1024)
            buf=window(read,entry["extents"],off+at,size)
            view=memoryview(buf)
            for start in range(0,size,BLOCK):
                h=base.copy()
                h.update(view[start:start+BLOCK])
                verify(h.digest()==parent[index:index+32],"signed content mismatch")
                index+=32
            if off:
                level.append(buf)
        verify(0<=len(parent)-index<BLOCK and not any(parent[index:]),"level bounds")
        parent=b"".join(level)
    return (entry["length"]+total)//BLOCK
