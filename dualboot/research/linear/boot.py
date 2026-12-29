# SPDX-License-Identifier: MIT
"""Run a read-only dm-linear test using the pinned GKI in QEMU, without disks."""
import sys
from pathlib import Path
import re, subprocess
from hashlib import sha256
if (Path.cwd().name!="linear" or not Path("/.dockerenv").is_file() or
    Path("/tmp") not in Path.cwd().parents or not Path.cwd().parent.name.startswith("bundle-m37.")):
    raise SystemExit("disposable lab required")
if sha256(Path("geometry.py").read_bytes()).hexdigest()!="094853033cb6b75204106eb2a5e9ee0b2a517a70b1cd0c39d7ba350f3f089878":
    raise SystemExit("wrong geometry")
sys.path[:0]=[str(Path.cwd()),str(Path("../diskless").resolve())]
from geometry import pinned,require,geometry
pinned("../diskless/diskless.py","8953db37a4bd5b4290de7faefc992a11405c3f228645a763a2af3805c641d0c5")
from diskless import archive
pinned("gki.raw","276924ebf7ce7594dadb2fea9bae554ec8ebd9447b67d091c99840c0da80ecd1")
pinned("mkfs.erofs","27db592399d40063668987f4dbebf550d0702322ef90a01e6a8619bad5e009aa")
pinned("init.cc","4f4c0a19344597307d81074b31712f55ae0eea4b52da3e1d7ceeedd2c5470e54")
require(len(sys.argv)==2 and re.fullmatch("trial[0-9]+",sys.argv[1]),"new run")
out=Path(sys.argv[1])
out.mkdir()
plan=geometry()
pinned("metadata.py","7f1de30fdc71ffde6430001369425b452f4650245ebd2604e42d122757b30781")
from metadata import fixtures
real,roots=fixtures(plan)
rows=[]
for name,parts in plan.items():
    s=",".join("{"+",".join(map(str,row))+"}" for row in parts)
    rows.append('{"'+name+'",'+str(len(parts))+',{'+s+'}}')
(out/"plan.h").write_text("constexpr Partition plan[]={\n"+",\n".join(rows)+"\n};\n")
subprocess.run(["g++","-std=c++20","-O2","-Wall","-Wextra","-Werror","-static","-s","-I"+str(out),
                "init.cc","-o",out/"init"],check=True,timeout=60)
init=(out/"init").read_bytes()
print("init",len(init),sha256(init).hexdigest())
images={}
for name in plan:
    folder=out/name
    folder.mkdir()
    (folder/"identity").write_text(name)
    image=out/(name+".erofs")
    subprocess.run(["./mkfs.erofs","-d0","-T1700000000","-U00000000-0000-0000-0000-000000000001",
                    "--all-root",image,folder],check=True,timeout=10)
    images[name]=image.read_bytes()
for case,expect in [("normal","clean"),("offset","table"),("cross-gap","boundary"),
                    ("bad-fs","mount"),("label","identity"),("pages","clean"),
                    ("torn","edge"),("header","edge"),("different-root","directory")]:
    samples=case in ("pages","torn","header","different-root")
    folder=out/case
    folder.mkdir()
    content=[(s,0o40755,b"",0,0) for s in ("dev","sys","proc","ram","mnt","images","roots")]
    content.extend([("dev/console",0o20600,b"",5,1),("init",0o100755,init,0,0),
                    ("scenario",0o100444,case.encode(),0,0)])
    content.extend(("images/"+name,0o100444,images["odm_a"] if case=="label" and name=="mi_ext_a"
                    else img,0,0) for name,img in (real if samples else images).items())
    if samples:
        content.extend(("roots/"+name,0o100444,roots["odm_a"] if name=="mi_ext_a" and case=="different-root"
                        else names,0,0) for name,names in roots.items())
    (folder/"rd").write_bytes(archive(content))
    args=["qemu-system-aarch64","-machine","virt,accel=tcg,gic-version=3,virtualization=off","-cpu","cortex-a710",
        "-nodefaults","-net","none","-display","none","-monitor","none","-serial","file:serial","-m","3072",
        "-no-reboot","-kernel",str(Path("gki.raw").resolve()),"-initrd","rd","-append",
        "console=ttyAMA0 earlycon=pl011,0x09000000 loglevel=7 init=/init panic=1"]
    subprocess.run(args,cwd=folder,check=True,timeout=40)
    log=(folder/"serial").read_bytes().replace(b"\r",b"").decode()
    tail=[s for s in log.splitlines() if s.startswith(("LINEAR ","READONLY "))]
    print(*tail,sep="\n")
    require("Kernel panic" not in log and "Linux version 6.1.75-android14" in log and
            "Restarting system" in log and log.count("LINEAR mode=")==1 and
            f"LINEAR mode={case} result={expect} " in log,case)
    if case in ("normal","pages"):
        if samples:require(log.count("ROOTS entries=103 cross_reads=7")==1,"roots")
        require(tail[-1].endswith("errno=0 maps=8 rows=15 edges=30 mounts=8"),"geometry")
        require(tail[:-1]==[f"READONLY {name} rows={len(p)} bytes={sum(x[1] for x in p)*512}"
                           for name,p in plan.items()],"all identities")
    else:require(len(tail)==1 and tail[0].endswith("mounts=0"),"false acceptance")
    print("PASS",case,expect)
