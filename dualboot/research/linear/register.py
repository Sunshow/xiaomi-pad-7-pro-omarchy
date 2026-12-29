# SPDX-License-Identifier: MIT
"""Exercise normal module registration in a diskless QEMU VM. No physical target."""
from hashlib import sha256
from pathlib import Path
import sys,re,subprocess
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
pinned("metadata.py","7f1de30fdc71ffde6430001369425b452f4650245ebd2604e42d122757b30781")
pinned("modules.cc","92b635daaf0d2628dfffbe7b2d48330f683243c2290a7544ad1fc4dfd96e793a")
from metadata import fixtures
require(len(sys.argv)==2 and re.fullmatch("register[0-9]+",sys.argv[1]),"new run")
out=Path(sys.argv[1])
out.mkdir()
plan=geometry()
images,labels=fixtures(plan)
content=[(s,0o40755,b"",0,0) for s in ("dev","sys","proc","ram","mnt","images","roots","samples")]
items=pinned("modules/list","e97f8079ce13b8070e75ef6837035aa7552edfea35c3c5d69d9583c879540023").decode().splitlines()
rows=[]
names=[]
for item in items:
    name,ref=item.split()
    require(re.fullmatch("[a-z0-9_]+",name) and name not in ("ufs_ffu","qcom_reboot_reason"),"module")
    data=pinned("modules/"+name+".ko",ref)
    rows.append('{"'+name+'",'+str(len(data))+'}')
    content.append(("samples/"+name+".ko",0o100400,data,0,0))
    names.append(name)
require(len(set(names))==len(names)==46,"inventory")
(out/"ordered.h").write_text("constexpr struct Item {const char *name; off_t bytes;} ordered[]={\n"+
                             ",\n".join(rows)+"\n};\n")
code=pinned("init.cc","4f4c0a19344597307d81074b31712f55ae0eea4b52da3e1d7ceeedd2c5470e54").decode()
require(code.count("int main() {")==code.count("    int loop=fixture();")==1,"test source")
code=code.replace("int main() {",'#include "modules.cc"\nint main() {')
code=code.replace("    int loop=fixture();","    registrations();\n    int loop=fixture();")
(out/"vm.cc").write_text(code)
(out/"plan.h").write_bytes(pinned("trial2/plan.h","0868e9799c4c8100fef7be0f122dfab6b94ef4f1640de20665b7db795fdc428c"))
subprocess.run(["g++","-std=c++20","-O2","-Wall","-Wextra","-Werror","-static","-s","-I.","-I"+str(out),
                out/"vm.cc","-o",out/"init"],check=True,timeout=60)
content.extend([("dev/console",0o20600,b"",5,1),("init",0o100755,(out/"init").read_bytes(),0,0),
                ("scenario",0o100444,b"pages",0,0)])
content.extend(("images/"+n,0o100444,x,0,0) for n,x in images.items())
content.extend(("roots/"+n,0o100444,x,0,0) for n,x in labels.items())
rd=archive(content)
(out/"rd").write_bytes(rd)
print("ramdisk",len(rd),sha256(rd).hexdigest())
args=["qemu-system-aarch64","-machine","virt,accel=tcg,gic-version=3,virtualization=off","-cpu","cortex-a710",
    "-nodefaults","-net","none","-display","none","-monitor","none","-serial","file:serial","-m","3072",
    "-no-reboot","-kernel",str(Path("gki.raw").resolve()),"-initrd","rd","-append",
    "console=ttyAMA0 earlycon=pl011,0x09000000 loglevel=6 init=/init panic=1 muyu.lab=virt-only"]
subprocess.run(args,cwd=out,check=True,timeout=60)
log=(out/"serial").read_bytes().replace(b"\r",b"").decode(errors="replace")
regs=re.findall(r"^REGISTER (\w+) errno=(\d+)$",log,re.M)
print("registered",len(regs),"failures",[(name,k) for name,k in regs if k!="0"])
print(*[s for s in log.splitlines() if s.startswith(("TOTAL ","LINEAR ","ROOTS "))],sep="\n")
require("Kernel panic" not in log and "Linux version 6.1.75-android14" in log
        and "Restarting system" in log and "ROOTS entries=103 cross_reads=7" in log
        and "LINEAR mode=pages result=clean " in log and [n for n,k in regs]==names,"incomplete test")
require("TOTAL accepted=46 of=46" in log and all(k=="0" for _,k in regs),"registration failure")
print("PASS virtual registration and read-only mapping")
