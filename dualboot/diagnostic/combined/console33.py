# SPDX-License-Identifier: MIT
"""QEMU-only. Seed an already populated previous console in a new virtual machine."""
from hashlib import sha256
from pathlib import Path
import shutil
import struct
import subprocess
import os
import sys

src=Path.cwd()
if not (Path("/.dockerenv").is_file() and src.name=="lab" and
        src.parent.name.startswith("bundle-m33.") and Path("/tmp") in src.parents):
    raise ValueError("isolated lab required")
sys.path.insert(0,str(src))
import pack33, compress32, wrap33

def read(p, pin):
    data=Path(p).read_bytes()
    if sha256(data).hexdigest()!=pin:
        raise ValueError(p)
    return data

def run(*args):
    subprocess.run(list(args),check=True,timeout=90)

def setup():
    wd=src.parent/"console"
    wd.mkdir()
    for p in src.iterdir():
        if (p.is_file() or p.name=="dt-lib") and p.name not in (
                "inplace-el2.dtb","linux-el2.z","loader-el2.efi","handoff_m33.py"):
            (wd/p.name).symlink_to(p)
    os.chdir(wd)
    read("/usr/bin/fdtput","bd712844d309ce60557a024ce5781a5e83c7291e7fc9e34df94740a32295637f")
    dt=Path("inplace-el2.dtb")
    dt.write_bytes(read(src/dt,compress32.DT["el2"]))
    node="/reserved-memory/ramoops@a7000000"
    run("fdtput","-c",dt,node)
    run("fdtput","-ts",dt,node,"compatible","ramoops")
    for k,v in [("reg",["0","a7000000","0","400000"]),("console-size",["200000"]),
                ("pmsg-size",["200000"]),("mem-type",["0"])]:
        run("fdtput","-tx",dt,node,k,*v)
    d=sha256(dt.read_bytes()).hexdigest()
    compress32.DT["el2"]=d
    compress32.compress("el2")
    z=Path("linux-el2.z").read_bytes()
    wrap33.VECTORS["el2"]=len(z),sha256(z).hexdigest()
    app=wrap33.wrap("el2")
    Path("loader-el2.efi").write_bytes(app)
    s=read(src/"handoff_m33.py","b5a47ef9a5efaf032072e1915175c082496fe0b272675da17cd115e45432e037").decode()
    for key,value in [
        ('from compress33 import kernel', f'''from compress33 import kernel
import compress32, pack33
compress32.DT["el2"]="{d}"
pack33.APPS["el2"]={len(app)},"{sha256(app).hexdigest()}"'''),
        ('    for name in ("boot", "data"):','''    args += ["-device","loader,file="+str(Path(sys.argv[2]+".ram").resolve())+",addr=0xa7000000,force-raw=on"]
    for name in ("boot", "data"):''')]:
        if s.count(key)!=1:
            raise ValueError(key)
        s=s.replace(key,value)
    Path("scenario.py").write_text(s)
    print("isolated QEMU DT and synthetic receiver",d,sha256(app).hexdigest())

def trial(name):
    tag=(b"Linux version lab #M32 SMP PREEMPT_DYNAMIC test\n"
         b"M32 guard=000000000001ffff treecopy=00000000000ef60f\n"
         b"M32 probe=00000000007fffff geometry=0fff\n")
    text={"match":tag,"stale":tag.replace(b"M32",b"M31"),"empty":b"",
          "short":tag[:-3]}[name]
    blob=struct.pack("<III",0x43474244,len(text),len(text))+text
    with Path(name+".ram").open("xb") as f:
        f.write(blob)
    with Path(name+".log").open("xb") as f:
        subprocess.run([sys.executable,"-Bu","scenario.py","el2",name],check=True,
                       stdout=f,stderr=subprocess.STDOUT,timeout=120)
    messages=(Path(name)/"printk.bin").read_bytes()
    prefix=b"M33 old_console="
    if messages.count(prefix)!=1:
        raise ValueError("missing or repeated observation")
    code=messages.split(prefix,1)[1][:2]
    print(name,code.decode(),flush=True)
    if code!={"match":b"0f","stale":b"01","empty":b"00","short":b"07"}[name]:
        raise ValueError("wrong console result")

if sys.argv[1:] == ["build"]:
    setup()
else:
    os.chdir(src.parent/"console")
    trial(sys.argv[1])
