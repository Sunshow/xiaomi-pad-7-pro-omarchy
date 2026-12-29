# SPDX-License-Identifier: MIT
"""Pinned unmodified GKI, local vendor archive and inert test PID 1 on QEMU only."""
from hashlib import sha256
from pathlib import Path
import sys
import subprocess
from tempfile import TemporaryDirectory


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def read(name, digest):
    p=Path(name)
    require(p.is_file() and not p.is_symlink(),name)
    data=p.read_bytes()
    require(sha256(data).hexdigest()==digest,name)
    return data


def main():
    base=Path.cwd()
    require(Path("/.dockerenv").is_file() and base.name=="feedback" and
            base.parent.name.startswith("bundle-m33.") and Path("/tmp") in base.parents,"isolated directory")
    src=read("guest32.cc","fa102ce79ef8225e22a726b9700075c62653787ad61e745518463f9d3b4f1905").decode()
    read("diskless.py","8953db37a4bd5b4290de7faefc992a11405c3f228645a763a2af3805c641d0c5")
    read("vendor32.py","750fbf5fe8a59c1e46ab97084f5716d971166b3ff91c8901584e8b3662217e24")
    vendor=read("vendor.data","a69f3b1fdbbc555686adf47f6537408dea026f5c2cc752388ebb345b046dcd72")
    sys.path.insert(0,str(base))
    import vendor32, diskless
    kernel=diskless.check_kernel()
    require(src.count("int main(void)")==src.count("\t\tstage();")==1,"reference")
    tag="static void stage(void) {"
    point='    assert(active == 1 && (current == 0 || current == 1) && is_slot_marked_successful(current) == 1);'
    require(src.count(tag)==src.count(point)==1,"slot reference")
    src=src.replace(tag,"static bool consistent_a;\n"+tag)
    src=src.replace(point,point+"""
    consistent_a = attempts == 1 && suffix == "_a" && early == suffix &&
                   later == suffix && current == 0 && active == 1 && is_slot_marked_successful(1);
""")
    src=src.replace("int main(void)",'#include "probe.cc"\nint main(void)')
    src=src.replace("\t\tstage();",r'''        stage();
        auto reason=attempts!=1 ? "conflict" : consistent_a ? "ok" : "slot";
        int result=channel(reason);
        dprintf(1,"MUYU CHANNEL rc=%d\n",result);''')
    with Path("test.cc").open("x") as f:
        f.write(src)
    subprocess.run(["g++","-std=c++17","-Os","-Wall","-Wextra","-Werror","-static","-s",
                    "test.cc","-o","receiver"],check=True)
    pid=Path("receiver").read_bytes()
    rows=[(d,0o40755,b"",0,0) for d in ("dev","sys","proc","cfg")]
    generic=diskless.archive(rows+[("dev/console",0o20600,b"",5,1),("init",0o100755,pid,0,0)])
    require(len(generic)<=2307770,"size")
    print("test only",sha256(pid).hexdigest(),len(generic),flush=True)
    for label,slot,extra,state in (
        ("a",b"a","","configured=1 bound=0 hosts=0 released=1"),
        ("b",b"b","","skipped slot"),
        ("conflict",b"a","androidboot.slot_suffix=_b ","skipped conflict"),
        ("reverse",b"b","androidboot.slot_suffix=_a ","skipped conflict"),
        ("repeated",b"a","androidboot.slot_suffix=_a ","skipped conflict")):
        rd=vendor[:-205]+generic.ljust(2307770+2374,b"\0")+vendor32.record(vendor[-205:],slot)
        opts=("init=/init bootconfig "+extra+"lab.pad=").ljust(1436-len("console=ttyAMA0 earlycon=pl011,0x09000000 loglevel=7 "),"z")
        require(len(rd)==22337604,"size")
        with TemporaryDirectory() as td:
            out=diskless.run(Path(td),kernel,rd,cpu="cortex-a710",el=2,extra=opts)
        with Path(label+".log").open("xb") as f:
            f.write(out)
        for line in out.splitlines():
            if line.startswith((b"MUYU-STAGE ",b"MUYU CHANNEL ")):
                print(label,line.decode())
        tail=extra.rstrip()[-1:].encode() if extra else slot
        expect=b"cfg="+slot+b" early="+slot+b" later="+tail+b" current="+tail+b" active=b sources="+(b"2" if extra else b"1")
        require(out.count(b"MUYU CHANNEL configured=")==int(label=="a"),"unexpected setup")
        for value in (b"Linux version 6.1.75-android14",b"MUYU-FILES fstab=12215 modules=1941 equal=1",expect,
                      b"MUYU CHANNEL "+state.encode(),b"MUYU CHANNEL rc=0",b"MUYU-LAB "):
            require(out.count(value)==1,(label,value))
        require(not any(v in out for v in (b"Kernel panic",b"Assertion",b"unpacking failed")),label)
        print("PASS",label)


if __name__=="__main__":
    main()
