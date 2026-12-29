# SPDX-License-Identifier: MIT
"""Build the in-memory observation program, with no device filtering or Android services."""
from pathlib import Path
from hashlib import sha256
import sys
root=Path.cwd()
if not (root.name=="probe" and root.parent.name.startswith("bundle-m41.") and
        Path("/tmp") in root.parents and Path("/.dockerenv").is_file()):
    raise SystemExit("isolated build only")
sys.path.insert(0,str(root))
from derive import get,replace,emit

p=get("old/panel40.h","272f8f2933be786e9a7857836b07e2c9a72176c58a7b9f0b7146e7665b717577")
p=replace(p,"    unsigned values","    const auto &f=returncheck::facts;\n    unsigned values")
p=replace(p,"suppliers,storage,clocks,voters,paths,signals39,detail40",
          "f.labels,f.tables,f.flags,f.bsg,r.position,r.alias,detail40")
emit("panel41.h",p)
s=get("old/integrate.h","b319e679547455dbe7179e82d28faed48d1518f23f3d5ca7a1600adc480ed347")
s=replace(s,"    if (unsigned code=check_parent(sys,parent,true)) return code;",
          """    if (unsigned code=returncheck::verify(sys,false)) return code;
    if (unsigned code=check_parent(sys,parent,true)) return code;""")
s=replace(s,"volumes::Audit audit;","volumes::Group audit;")
s=replace(s,"        if (!post) volumes::result.post=1;",
          """        if (!post) post=returncheck::verify(sys,true);
        if (!post) volumes::result.post=1;""")
emit("integrate.h",s)
s=get("probe40.cc","e5fc378345ff884cc73e7aab0eceaa2a3055fa759bc15c7a616fe1e639c0518c")
s=replace(s,'#include "panel40.h"','#include "readback.h"\n#include "panel41.h"')
s=replace(s,'#include "integrate.h"','#include "device.h"\n#include "integrate.h"')
s=replace(s,"STORAGE40 input","STORAGE41 input")
emit("probe41.cc",s)
s=get("old/compile40.py","9aa0fed5149c353b6efe2a409abaccba6da7d2deddd7aa52405361b01db88dd9")
for a,b in (("M40","M41"),("bundle-m40.","bundle-m41."),("storage=40","storage=41"),
            ("af3bfed474094231284dcf7a0b3377f756f7467992f87c393ec31aebbb127a32",
             "7fb6c2596104d03129bdec74af6c78125014a165a626772653ad1f2f70cd2c06"),
            ('"probe40.cc","-lz"', '"-DOPENSSL_API_COMPAT=0x10100000L","probe41.cc","-lz","-lcrypto"'),
            ('from diskless import archive', '''from diskless import archive
checked("layout.h","89b94203ee67a67e5683b4fba134b8f62d37ae3337967a0405bd912a6fd80c78")
checked("manifest.h","01e4445e84196ebd6b4d8ac6d8430a1e38f0b1a9e5841ea4c8944299af60e154")
checked("/usr/lib/aarch64-linux-gnu/libcrypto.a","ff34c134d71b719dc7aa88c1de26ea59809c1045dd229af39b5173ee1c798954")'''),
            ('Path("plan.h").write_text("\\n".join(table+["};",""]))',
             'require(checked("plan.h","ed8c2e071285d2d35300cbc53353eee09673bd960350797caddc7acc91f46754").decode()=="\\n".join(table+["};",""]),"driver table")')):
    s=replace(s,a,b)
emit("compile41.py",s)
