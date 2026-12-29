# SPDX-License-Identifier: MIT
"""Add numeric outputs to the pinned #M34 temporary Linux. No new device I/O."""
from hashlib import sha256
from pathlib import Path


def edit(name, pin, pairs):
    p=Path(name)
    data=p.read_bytes()
    if not Path("/.dockerenv").is_file() or Path.cwd().name!="k35" or sha256(data).hexdigest()!=pin:
        raise ValueError(name)
    s=data.decode()
    for a,b,count in pairs:
        if s.count(a)!=count:
            raise ValueError((name,a,s.count(a)))
        s=s.replace(a,b)
    p.write_text(s)
    print(name,sha256(p.read_bytes()).hexdigest())

edit("init/main.c","76134389e2f634c2d2018272b2695243f17ab11b4a463d0338cef707e8ff2b7f",[
    ("u64 cfg33 = a[149]", "u64 platform = a[155], banks = a[156], display = a[157], plan = a[158];\n\tu64 cfg33 = a[149]",1),
    ('pr_info("M34 screen=',r'''pr_info("M35 platform=%016llx coverage=%016llx efi_view=%016llx plan=%016llx\n",
            platform, banks, display, plan);
    pr_info("M34 screen=''',1),
    ('pr_info("M34 ', 'pr_info("M35 ', 20)])
edit("fs/pstore/ram.c","417c1e4f848900cc0a4740893aca4148b571433ae372d893d2c003c1c7bfd8a0",[
    ('M34 old_console=', 'M35 old_console=',1),("previous_m33","previous_m34",2),("M33 ","M34 ",3)])
edit("init/Makefile","ceb4b67a683c7179eba5f123aaa38ad3e45de92953cdb0970ecc3de0dd20c7a8",[
    ("KBUILD_BUILD_VERSION := M34","KBUILD_BUILD_VERSION := M35",1)])
