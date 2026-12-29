# SPDX-License-Identifier: MIT
"""Private, non-runnable EROFS samples. Only the edge pages are accepted."""
import base64
import json
import struct
from geometry import require,pinned

def fixtures(plan):
    data=json.loads(pinned("pages.json","235304ad2ac15221b2b4a5938fce21b1d14ddf3de298d62b44a7d2e368b9e01e"))
    table=json.loads(pinned("super.json","12fa9019b5b0efbf94ffa208d14f243be41500d3eb5eaff99ac5ea929207c11b"))[0]
    require(set(data)==set(plan),"names")
    pages={}
    labels={}
    for name,rows in plan.items():
        d=data[name]
        require(set(d)=={"names","pages"} and d["names"]==sorted(set(d["names"])) and
                {".",".."}<=set(d["names"]) and len(d["names"])<64,"directory")
        require(all(0<len(s.encode())<256 and "/" not in s and "\0" not in s for s in d["names"]),"entry")
        labels[name]=b"".join(s.encode()+b"\0" for s in d["names"])
        keys=[str((p+delta)*512) for _,length,p in rows for delta in (0,length-8)]
        require(set(keys)==set(d["pages"]) and len(keys)==len(set(keys)),"edge pages")
        chunks=[base64.b64decode(d["pages"][k],validate=True) for k in keys]
        block=chunks[0]
        require(all(len(v)==4096 for v in chunks) and block[1024:1028]==bytes.fromhex("e2e1f5e0")
                and block[1036]==12 and struct.unpack_from("<I",block,1060)[0]*4096==table[name]["fsbytes"],
                "EROFS")
        pages[name]=b"".join(chunks)
    require(sum(map(len,pages.values()))==122880 and sum(x.count(b"\0")-2 for x in labels.values())==103,
            "totals")
    return pages,labels
