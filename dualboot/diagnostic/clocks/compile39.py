# SPDX-License-Identifier: MIT
"""Stage the clock trial from the audited M38 PID 1 into an empty overlay."""
from pathlib import Path
import hashlib
def src(name,pin):
    b=(Path(__file__).resolve().parent.parent/"storage"/name).read_bytes()
    if hashlib.sha256(b).hexdigest()!=pin:raise ValueError(name)
    return b.decode()
def once(s,x,y):
    if s.count(x)!=1:raise ValueError(x)
    return s.replace(x,y)
def output(name,s):
    with Path(name).open("x") as f:f.write(s)
code=src("probe.cc","0d772db123b7147e6dd36afd69fe313314d475f76cb52f29be9cc0c7168357aa")
for k,v in [
    ('"panel.h"','"panel39.h"\n#include "choose.h"'),
    ('static unsigned load() {','#include "observe39.h"\nstatic int files[48];\nstatic unsigned load() {'),
    ('sizeof(*ordered)==46','sizeof(*ordered)==48'),("    int files[46];\n",""),
    ('for (int fd:files) {','for (unsigned i=0;i<46;++i) {\n        int fd=files[i];'),
    ('        if (!panel(code,true)) code=211;',r'''        observe(sys);
        if (!panel(code,true)) code=211;
        for (unsigned stage=1;stage<=2;++stage) {
            if (!need_clock(stage,code,storage,suppliers,available,clocks,voters,paths)) continue;
            // Retain the baseline, then recheck before touching a clock.
            sys.state();
            if (storage!=1 || exists("/sys/class/block/sda") ||
                !need_clock(stage,code,storage,suppliers,available,clocks,voters,paths)) break;
            row=stage;
            index38=46+stage;
            int fd=files[index38-1];
            if (!panel(100+index38)) {code=211; break;}
            if (syscall(SYS_finit_module,fd,"",0)) code=failure(300+index38);
            else if (close(fd)) code=failure(207);
            else code=inspect(sys);
            observe(sys);
            if (!panel(code,true)) code=211;
        }'''),
    ("STORAGE38","STORAGE39"),("sleep(9)","sleep(45)")]:
    code=once(code,k,v)
output("probe.cc",code)
prep=src("build_probe.py","378d582d4de1f907877ccaecb3bfee840cd4b7ffd20b460ad31d73e45cea3b39")
for k,v in [
    ("M38 initramfs","M39 initramfs"),("bundle-m38.","bundle-m39."),("muyu.storage=38","muyu.storage=39"),
    ("modules/list","modules/ordered"),("len(modules)==46","len(modules)==48"),("4932960","5226136"),
    ("e97f8079ce13b8070e75ef6837035aa7552edfea35c3c5d69d9583c879540023","9e465f55184c65c79a877ed5ee7cab760a8ac5293d174efd9fea9ef4076d20e7"),
    ("23eab2336f6dd9d90310f7c817b5c880f9e6166e11786d1198c1c3413fcc45e1","a024d08e4fe2a1a0f682dd9728577aeee193c04b7543219ce661da9238213b80"),
    ("e953dad0ee9483eb9170bddf9692522834a5faa2ac3248836045da6b3ebd9270","0e2e603e53984755e34aa50e3f06e174ee00e2108028f51b3c295284d44929e5")]:
    prep=once(prep,k,v)
output("build_probe.py",prep)
