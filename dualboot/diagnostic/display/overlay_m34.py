# SPDX-License-Identifier: MIT
"""Add numeric outputs to the pinned #M33 temporary Linux. No new device I/O."""
from hashlib import sha256
from pathlib import Path


def edit(name, pin, pairs):
    p=Path(name)
    data=p.read_bytes()
    if not Path("/.dockerenv").is_file() or Path.cwd().name!="k34" or sha256(data).hexdigest()!=pin:
        raise ValueError(name)
    s=data.decode()
    for a,b,count in pairs:
        if s.count(a)!=count:
            raise ValueError((name,a,s.count(a)))
        s=s.replace(a,b)
    p.write_text(s)
    print(name,sha256(p.read_bytes()).hexdigest())


edit("init/main.c","7891bf97c000d160097249aab898159539e2d863e7b820de4f4844dc66584c10",[
    ("u64 cfg33 = a[149]", "u64 screen = a[152], policy = a[153], target = a[154];\n\tu64 cfg33 = a[149]",1),
    ('pr_info("M33 check=',r'''pr_info("M33 screen=%016llx policy=%016llx target=%016llx\n",
            screen, policy, target);
    pr_info("M33 check=''',1),
    ('pr_info("M33 ', 'pr_info("M34 ', 20)])
edit("fs/pstore/ram.c","9937495507d6398801c3420a227071ddaef0adf44ed0c6d936a293d8b9afb7e6",[
    ('M33 old_console=', 'M34 old_console=',1),("previous_m32","previous_m33",2),("M32 ","M33 ",3)])
edit("init/Makefile","7032dbb8daa2358f13d8a32871f0ab55cfa5ced4a274fb29dd303c87ac899e2f",[
    ("KBUILD_BUILD_VERSION := M33","KBUILD_BUILD_VERSION := M34",1)])
