# SPDX-License-Identifier: MIT
"""Verify the alternative /system tree against a previously signed reference.

This machine-dependent regression test uses saved *ordinary* files, not a
device. It depends on full libavb verification of this exact reference.
"""
from hashlib import sha256
from pathlib import Path
import struct
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'verified'))
from sequence import order, manifest, verify, evidence

SIGNED = "b4de1799ac26a7d932229afda0016e06fad2e993cd81be517f142614db843d48"
OFFLINE = "dae8a3ec5be554301271d7adfac12ab14d5b59b4ad968a7ae4a54c43f07e7fad"
TREE = "fe196757f1343c802c9f7b7d74c63c4de3f742baffb7ad57139cd5e176da71bf"


def system(blob, signed):
    verify(len(blob)==(2816 if signed else 832) and blob[:4]==b"AVB0","header")
    auth,aux,algorithm=struct.unpack_from(">QQI",blob,12)
    verify((auth,aux,algorithm)==((320,2240,1) if signed else (0,576,0)),"metadata profile")
    off,size=struct.unpack_from(">QQ",blob,96)
    verify(off+size<=aux and size%8==0 and off%8==0,"region")
    cursor=256+auth+off
    end=cursor+size
    trees=[]
    while cursor<end:
        verify(cursor+16<=end,"truncated descriptor")
        tag,length=struct.unpack_from(">QQ",blob,cursor)
        verify(length%8==0 and cursor+16+length<=end,"frame")
        record=blob[cursor:cursor+16+length]
        if tag==1:
            verify(len(record)>=180,"hashtree header")
            n,salt,digest=struct.unpack_from(">III",record,104)
            verify(180+n+salt+digest<=len(record),"fields")
            if record[180:180+n]==b"system":
                trees.append(record)
        cursor+=16+length
    verify(len(trees)==1 and len(trees[0])==256,"exactly one system tree")
    return trees[0]


def match(a,b,entry):
    d=system(a,True)
    verify(d==system(b,False) and sha256(d).hexdigest()==TREE,"different tree")
    verify(sha256(a).hexdigest()==SIGNED and sha256(b).hexdigest()==OFFLINE,"changed release")
    verify(struct.unpack_from(">IQQQII",d,16)==(1,entry["length"],entry["length"],entry["tree"],4096,4096),
           "tree geometry")
    verify(d[72:104]==b"sha256".ljust(32,b"\0") and struct.unpack_from(">III",d,104)==(6,32,32)
           and d[186:218].hex()==entry["salt"] and d[218:250].hex()==entry["root"],"tree reference")
    return d


def branch(text,standalone):
    head=["Returning avb_handle with status: Success","Error verifying vbmeta image: OK_NOT_SIGNED"]
    local=["Found unknown public key used to sign /system",
           "Returning avb_handle for '/system' with status: VerificationError"]
    fallback=["Failed to load offline vbmeta for /system","Fallback to built-in hashtree for /system"]
    selected,other=(local,fallback) if standalone else (fallback,local)
    verify(all(m not in text for m in other),"conflicting /system events")
    verify(text.count("VerificationError")==int(standalone),"extra verification failure")
    order(text,head+selected+["Built verity table: '1 /dev/block/dm-2 /dev/block/dm-2 ",
                             "init: init first stage completed!","init: init second stage started!"])
    return head+selected


def test(d,signed):
    table=manifest((d/"../../m42/stock/coverage.json").read_bytes())
    source=d/"../verified/signed-system.bin"
    for p,n in ((source,854216704),(signed,131072)):
        verify(p.is_file() and not p.is_symlink() and p.stat().st_size==n,"release file")
    with source.open("rb") as f:
        f.seek(-4096-64,2)
        magic,major,minor,image,offset,length=struct.unpack(">4sIIQQQ28x",f.read(64))
        verify((magic,major,minor,image,offset,length)==(b"AVBf",1,0,847466496,860905472,832),"footer")
        b=f.read(length)
    a=signed.read_bytes()[:2816]
    tree=match(a,b,table["system"])
    print("PASS /system descriptor equality",len(tree),sha256(tree).hexdigest())
    k=b.index(tree)
    for i in range(len(tree)):
        try:
            match(a,b[:k+i]+bytes([b[k+i]^1])+b[k+i+1:],table["system"])
        except ValueError:
            continue
        raise ValueError("tree byte accepted")
    print("PASS 256 tree changes refused")
    for name in ("measure4","minimal5"):
        text=(d/name/"serial").read_text()
        evidence(text,table)
        standalone=name=="minimal5"
        events=branch(text,standalone)
        for marker in events:
            for n in (0,2):
                try:
                    branch(text.replace(marker,marker*n),standalone)
                except ValueError:
                    continue
                raise ValueError("missing or duplicated step accepted")
        print("PASS",name,"standalone VerificationError observed" if standalone else "built-in fallback observed",
              "and 8 negative cases")


if __name__=="__main__":
    verify(len(sys.argv)==3,"usage: footer.py LOG_DIRECTORY VBMETA_SYSTEM")
    test(Path(sys.argv[1]),Path(sys.argv[2]))
