# SPDX-License-Identifier: MIT
"""Boot only unconnected QEMU virt. Require fail-closed dm-verity and clean teardown."""
import base64
from hashlib import sha256
import json
from pathlib import Path
import re
import struct
import subprocess
import sys

here=Path.cwd()
probe=here.parent/"probe"
def check(cond,msg):
    if not cond:
        raise ValueError(msg)
def read(p,pin):
    p=Path(p)
    check(p.is_file() and not p.is_symlink(),p)
    b=p.read_bytes()
    check(sha256(b).hexdigest()==pin,p)
    return b

check(here.name=="vm" and here.parent.name.startswith("bundle-m43.") and Path("/tmp") in here.parents
      and Path("/.dockerenv").is_file() and re.fullmatch("run[0-9]+",sys.argv[1]),"isolated VM only")
read("diskless.py","8953db37a4bd5b4290de7faefc992a11405c3f228645a763a2af3805c641d0c5")
read("guard.inc","234f3397a046284101b7567446c81b0be112f15f4817577c86ea6f1f5158770e")
read(probe/"plan.h","ed8c2e071285d2d35300cbc53353eee09673bd960350797caddc7acc91f46754")
read(probe/"descriptors.inc","f9ad9e24902d009e13b0dad3a286dcee6ba601c239f30d9749ecb9fb2eeffd4f")
read(probe/"manifest.h","01e4445e84196ebd6b4d8ac6d8430a1e38f0b1a9e5841ea4c8944299af60e154")
sys.path.insert(0,str(here))
from diskless import archive,check_kernel
kernel=check_kernel()
work=here/sys.argv[1]
work.mkdir()
subprocess.run(["g++","-std=c++20","-Werror","-Wall","-Wextra","-Os","-static","-s",
                "-I"+str(probe),"kernel.cc","-lz","-o",str(work/"init")],check=True)
sample=read("full.bin","65ca068cc29bbfb6403c328a827fe19eb4079539e9d868bb4b2c970484eaae80")
lp=read(probe/"lp.bin","615d12f0942455a9ac491085c7172edf79775484fc4719d3d35c400821e039be")
pages={i+4096:lp[i:i+4096] for i in range(0,len(lp),4096)}
for pos in range(0,len(sample),4104):
    off=struct.unpack_from("<Q",sample,pos)[0]
    check(off not in pages,"duplicate")
    pages[off]=sample[pos+8:pos+4104]
boundary=json.loads(read(probe/"pages.json","235304ad2ac15221b2b4a5938fce21b1d14ddf3de298d62b44a7d2e368b9e01e"))
for record in boundary.values():
    for off,enc in record["pages"].items():
        buf=base64.b64decode(enc,validate=True)
        check(pages.setdefault(int(off),buf)==buf,"edge disagreement")
manifest=json.loads(read(probe/"coverage.json","c9c4352952d14b0ab818598989d6592e8ef51fc1919cdd2937286a3cc357a205"))
def physical(name,at):
    d=manifest[name]
    for pos,n in d["extents"]:
        if at<n:
            check(pos+at in pages,"missing page")
            return pos+at
        at-=n
    raise ValueError("bounds")

program=(work/"init").read_bytes()
print("init",len(program),sha256(program).hexdigest(),len(pages),"pages",flush=True)
common=[(d,0o40755,b"",0,0) for d in ("sys","dev","ram")]+[
        ("dev/console",0o20600,b"",5,1),("init",0o100755,program,0,0)]
for case,code,n in (("ok",0,8),("data",715,1),("tree",715,1),("last",715,8),("mid",504,4),("end",570,8)):
    folder=work/case
    folder.mkdir()
    change={"data":physical("system",manifest["system"]["length"]//8192*4096),
            "tree":physical("system",manifest["system"]["length"]),
            "last":physical("odm",manifest["odm"]["length"]-4096)}.get(case)
    data=b"".join(struct.pack("<Q",p)+(b if p!=change else b[:-1]+bytes([b[-1]^1])) for p,b in sorted(pages.items()))
    image=archive(common+[("samples",0o100400,data,0,0),("stop",0o100400,case.encode(),0,0)])
    (folder/"rd").write_bytes(image)
    subprocess.run(["/usr/bin/qemu-system-aarch64","-no-user-config","-nodefaults",
        "-machine","virt,accel=tcg,gic-version=3,virtualization=off","-cpu","cortex-a710","-smp","2",
        "-net","none","-display","none","-monitor","none","-serial","file:serial","-m","2048",
        "-no-reboot","-kernel",str(kernel),"-initrd","rd","-append",
        "console=ttyAMA0 earlycon=pl011,0x09000000 loglevel=7 init=/init panic=1"],
        cwd=folder,timeout=44,check=True,stdin=subprocess.DEVNULL)
    log=(folder/"serial").read_text(errors="replace")
    lines=[line for line in log.splitlines() if line.startswith("RESULT43 ")]
    print(case,*lines,flush=True)
    check(len(lines)==1 and lines[0].startswith(f"RESULT43 code={code} line=0 map={n} ") and
          f" release={n} removed={n} clean=0 " in lines[0] and
          "Linux version 6.1.75-android14" in log and "Restarting system" in log and
          not re.search(r"BUG:|panic -|Oops:|WARNING: CPU:|unpacking failed",log),case)
    if case in ("ok","end"):
        check("readers=8 reads=26 checked=8 names=103 mounts=8 unmount=8" in lines[0],case)
    if change:
        check(" io=5 " in lines[0] and "verity" in log,case)
    print("PASS",case,flush=True)
