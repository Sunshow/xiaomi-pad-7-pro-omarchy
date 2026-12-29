# SPDX-License-Identifier: MIT
"""Specialize the pinned RAM / 39 copy, in an empty isolated build directory."""
from pathlib import Path
from hashlib import sha256
root=Path.cwd()
if not (root.name=="probe" and root.parent.name.startswith("bundle-m40.") and
        Path("/tmp") in root.parents and Path("/.dockerenv").is_file()):
    raise SystemExit("private lab only")
def read(name,pin):
    p=Path(name)
    if p.is_symlink() or sha256(p.read_bytes()).hexdigest()!=pin:raise ValueError(name)
    return p.read_text()
def once(s,a,b):
    if s.count(a)!=1:raise ValueError(a)
    return s.replace(a,b)
def emit(name,s):
    with open(name,"x") as f:f.write(s)
    print(name,sha256(s.encode()).hexdigest())
read("checks.h","6eefc901616f44039f4150f20f15d343b29331f978f08607d40c080e4b2ef91b")
read("choose.h","13fdfed1b78458ea46265c4db825b90bf1669162918d92543ff16510a664c60c")
read("manifest.h","01e4445e84196ebd6b4d8ac6d8430a1e38f0b1a9e5841ea4c8944299af60e154")
obs=read("observe39.h","4b3ec46a25e97a6f2c81a0c1bca9b8dfd1304c0f9da224bf7a83f4f86e8f98aa")
obs=once(obs,"auto has=","detail40|=category40(s);\n        auto has=")
emit("observe40.h",obs)
src=read("probe.cc","1f6fae88da0bc90f26bbb91350ff0ee5be6c34948f79ad7ac1573f65dfae8f08")
src=once(src,"mount persistent storage","mount writable storage")
src=once(src,'#include "panel39.h"','#include "volumes.h"\n#include "panel40.h"\n#include "signals.h"')
src=once(src,'#include "observe39.h"','#include "observe40.h"\n#include "integrate.h"')
src=once(src,"    if (!panel(160))","    if (!safe_log()) return 479;\n    if (!panel(160))")
src=src.replace("if (!panel(code,true))","if (!panel(code?code:179,true))")
src=once(src,"    }\n    if (viewport>=0",'''        if (!code) code=run40(sys);
        if (!panel(code,true)) code=211;
    }
    if (viewport>=0''')
src=once(src,"STORAGE39","STORAGE40")
emit("probe40.cc",src)
build=read("build_probe.py","69a481ae726504655eeb85ba97dcf5e2691cacbd05b822065abb928c5b561191")
for a,b in (("M39 initramfs","M40 initramfs"),("bundle-m39.","bundle-m40."),("muyu.storage=39","muyu.storage=40"),
    ("probe.cc","probe40.cc"),("a024d08e4fe2a1a0f682dd9728577aeee193c04b7543219ce661da9238213b80",
     "af3bfed474094231284dcf7a0b3377f756f7467992f87c393ec31aebbb127a32")):
    build=once(build,a,b)
emit("compile40.py",build)
