# SPDX-License-Identifier: MIT
"""Build an inert #M36 comparison. Never install the copied input or call the GKI."""
from hashlib import sha256
from pathlib import Path

def read(path, ref):
    raw=Path(path).read_bytes()
    if sha256(raw).hexdigest()!=ref:
        raise ValueError(path)
    return raw

s=read("display35.c","28618a907a62deaf7b453f13f7abc4a82f322dcae6ff018491ac4b800e77f8a1").decode()
read("coverage35.h","dea4d9dfe897949bc4bbc673c10802a37fd6b661fa1a8fda241b5c5d4ceb5528")
read("view36.lz4","7cd45536a3eba4ef8b5ba36aca8dc11a4497975d40080cf3c203f8c00cbdf97f")
read("values36.inc","2f0d19e025074a4ee0de0af7a6ebc1a96e411cb3db17cc3e4e7ad58da678f363")
s=s[:s.index("// This is an inert")] + """// A private copy only. The simulated diskless input is never launched here.
#include "board36.h"
""" + s[s.index('#include "coverage35.h"'):]
for a,b in [
    ("void display35(", "void display36("),
    ("parts,word33 out[14]", "parts,word33 out[18]"),
    ("    if (!survey35(dt,out)) return;",'''    (void)survey35(dt,out);
    identity36(dt,out);
    word33 stage=1;
    if ((out[13]&61)==61) stage|=2;
    if (out[14]==0x0f007f7f && out[15]==0x20040808202531ULL) stage|=4;
    if (out[17]==8 && end_view36-view36==VIEW36_BYTES) stage|=8;
    out[17]=stage;
    if (stage!=15) return;'''),
    ("i<579744?0x5a:0;", "i<VIEW36_BYTES?view36[i]:0;"),
    ("i<579744?0x5a:0);", "i<VIEW36_BYTES?view36[i]:0);"),
    ("        if (!mismatch && clean33(a,b,off)) *m|=64;",
    """        if (!mismatch && clean33(a,b,off)) {
            *m|=64;
            out[17]|=16;
            word33 review[18]={0};
            identity36(scratch,review);
            if (review[14]==out[14] && review[15]==out[15] &&
                coverage35(scratch)==out[11] && policy34(scratch)==(out[8]&~64ULL) &&
                value32(scratch,host,"status",disabled) && value32(scratch,phy,"status",disabled))
                out[17]|=32;
        }"""),
    ("    if (!memcmp(dst,rd,len)) *m|=128;", "    if (!memcmp(dst,rd,len)) { *m|=128; out[17]|=64; }")]:
    if s.count(a)!=1:raise ValueError(a)
    s=s.replace(a,b)
with Path("display36.c").open("x") as f:f.write(s)
