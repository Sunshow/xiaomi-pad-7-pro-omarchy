# SPDX-License-Identifier: MIT
"""Add numeric outputs to the pinned #M35 temporary Linux. No new device I/O."""
from hashlib import sha256
from pathlib import Path


def edit(name, pin, pairs):
    p=Path(name)
    data=p.read_bytes()
    if not Path("/.dockerenv").is_file() or Path.cwd().name!="k36" or sha256(data).hexdigest()!=pin:
        raise ValueError(name)
    s=data.decode()
    for a,b,count in pairs:
        if s.count(a)!=count:
            raise ValueError((name,a,s.count(a)))
        s=s.replace(a,b)
    p.write_text(s)
    print(name,sha256(p.read_bytes()).hexdigest())

edit("init/main.c","e315696fd104e02119cacf635a098bb74d7aab7eafb1e618cf04a407431d2b39",[
    ("u64 cfg33 = a[149]", "u64 ids = a[159], widths = a[160], attr = a[161], stage = a[162];\n\tu64 cfg33 = a[149]",1),
    ('pr_info("M35 platform=',r'''pr_info("M36 ids=%016llx widths=%016llx attr=%016llx stage=%016llx\n",
            ids, widths, attr, stage);
    pr_info("M35 platform=''',1),
    ('pr_info("M35 ', 'pr_info("M36 ', 21)])
edit("fs/pstore/ram.c","18e687ac76c26b58593685d47994ad6912239dd560f0a16158314a46c3207698",[
    ('M35 old_console=', 'M36 old_console=',1),("previous_m34","previous_m35",2),("M34 ","M35 ",3)])
edit("init/Makefile","1b6cd7af4132eadcdbb9616e4d7648b206673b78f7261e4620abd0a592f764fe",[
    ("KBUILD_BUILD_VERSION := M35","KBUILD_BUILD_VERSION := M36",1)])
