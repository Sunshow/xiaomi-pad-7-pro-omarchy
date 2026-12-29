# SPDX-License-Identifier: MIT
"""Keep the previously reviewed linear, boundary and cleanup checks."""
import hashlib
import json
from pathlib import Path

def ensure(condition, msg):
    if not condition:
        raise ValueError(msg)

def pinned(file, pin):
    p = Path(file)
    ensure(p.is_file() and not p.is_symlink() and hashlib.sha256(p.read_bytes()).hexdigest()==pin, file)
    return p.read_text()

def change(s, old, new):
    ensure(s.count(old)==1, old)
    return s.replace(old, new)

def emit(name, value):
    with Path(name).open("x") as out:
        out.write(value)
    print(name, hashlib.sha256(value.encode()).hexdigest())

def generate():
    ensure(Path.cwd().name=="probe" and Path.cwd().parent.name.startswith("bundle-m43.")
           and Path("/tmp") in Path.cwd().parents and Path("/.dockerenv").is_file(), "private lab")
    table=json.loads(pinned("coverage.json","c9c4352952d14b0ab818598989d6592e8ef51fc1919cdd2937286a3cc357a205"))
    layout=pinned("manifest.h","01e4445e84196ebd6b4d8ac6d8430a1e38f0b1a9e5841ea4c8944299af60e154")
    rows=["constexpr Descriptor descriptors[]={"]
    reads=0
    for i,(key,entry) in enumerate(sorted(table.items())):
        desc=[]
        off=0
        reads+=3
        for start,size in entry["extents"]:
            if 0 < off*512 < entry["length"]:
                reads+=2
            desc.append("{%d,%d,%d}"%(off,size//512,start//512))
            off+=size//512
        expected='{"%s_a",%d,{%s}}'%(key,len(desc),",".join(desc))
        ensure(layout.splitlines()[i+1].rstrip(",")==expected,key)
        rows.append('{"%s_a",%d,%d,"%s","%s"},' %
                    (key,entry["length"]//4096,entry["tree"]//4096,entry["root"],entry["salt"]))
    print("Expected reads",reads)
    rows.append("};")
    rows.append("constexpr unsigned expected43=%d;"%reads)
    emit("descriptors.inc","\n".join(rows)+"\n")
    s=pinned("volumes.h","c95ec5498802e8ac8c616ee92bd728a5de575e9359787f3bcec995deae6b58ff")
    s=change(s,"struct Audit {", '#include "verity.inc"\nstruct Audit {\n    Verity seal;')
    s=change(s,'if (mount(dst.c_str(),mountpoint,', '''if (auto code=seal.attach(ctl,index,target,fd,sectors)) return code;
        if (mount(seal.node.c_str(),mountpoint,''')
    s=change(s,"directory(index,target,","directory(index,seal.id,")
    s=change(s,"        if (fd>=0) { if (close(fd))", """        if (!mounted && !seal.release()) result.cleanup|=512;
        if (fd>=0) { if (close(fd))""")
    s=change(s,"if (created && !mounted)", "if (created && !mounted && !seal.created)")
    s=change(s,'#include "coexist.inc"','#include "together.inc"')
    emit("protected.h",s)
    s=pinned("coexist.inc","647dd99a57b73a680fcd612487d1da0b3a983c1f22e0928473b5534bafeede75")
    s=change(s,'!items(sub+"/holders")','!u.seal.link()')
    s=s.replace("unit[0].target","unit[0].seal.id").replace("u.target","u.seal.id")
    s=change(s,"minor(u.seal.id)","minor(u.target)")
    s=change(s,"number(u.seal.id)","number(u.target)")
    s=change(s,"        result.alias=1;", """        for (auto &u:unit) {
            if (!u.seal.status(true) || !u.seal.status(false) || !u.seal.link()) return 718;
            ++audit43.checked;
        }
        result.alias=1;""")
    s=change(s,"        unwind(base);","""        if (!code) for (auto &u:unit)
            if (!u.seal.status(false) || !u.seal.status(true) || !u.seal.link()) {code=719;break;}
        unwind(base);
        if (!code && (audit43.removed!=8 || audit43.checked!=8 || audit43.ready!=8 ||
            audit43.reads!=expected43)) code=720;""")
    emit("together.inc",s)

if __name__=="__main__":
    generate()
