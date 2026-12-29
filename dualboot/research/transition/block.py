# SPDX-License-Identifier: MIT
"""Observe standard Linux per-device read-only behavior on a fresh loop only."""
from pathlib import Path
from hashlib import sha256
import re
import subprocess
import sys
src=Path(__file__).resolve().parent
sys.path.insert(0,str(src))
from build import check,require

check()
sys.path.insert(0,str(Path.cwd()))
from diskless import archive
require(len(sys.argv)==2 and re.fullmatch("block[0-9]+",sys.argv[1]),"new trial")
dest=Path.cwd().parent/sys.argv[1]
dest.mkdir()
vm=Path("vm.cc").read_text()
guard=vm[:vm.index("using U =")] + vm[vm.index("static constexpr unsigned roflags"):vm.index("[[noreturn]]")]
(dest/"virt.inc").write_text(guard)
(dest/"devices.inc").write_bytes((src/"devices.inc").read_bytes())
(dest/"block.cc").write_bytes((src/"block.cc").read_bytes())
subprocess.run(["g++","-std=c++20","-O2","-Werror","-Wall","-Wextra","-static","-s","block.cc","-o","init"],
               check=True,cwd=dest,timeout=45)
program=(dest/"init").read_bytes()
print("fixture",len(program),sha256(program).hexdigest())
for case in ("rules","control","parent","children","both"):
    wd=dest/case
    wd.mkdir()
    rows=[(p,0o40755,b"",0,0) for p in ("sys","dev","ram")]
    rows+=[("dev/console",0o20600,b"",5,1),("init",0o100755,program,0,0),("kind",0o100400,case.encode(),0,0)]
    (wd/"rd").write_bytes(archive(rows))
    args=["qemu-system-aarch64","-machine","virt,accel=tcg,gic-version=3,virtualization=off",
          "-cpu","cortex-a710","-nodefaults","-net","none","-display","none","-monitor","none",
          "-serial","file:serial","-m","3072","-no-reboot","-kernel",str(Path.cwd()/"gki.raw"),
          "-initrd","rd","-append","console=ttyAMA0 earlycon=pl011,0x09000000 loglevel=6 init=/init panic=1"]
    subprocess.run(args,cwd=wd,timeout=45,check=True)
    log=(wd/"serial").read_bytes().replace(b"\r",b"").decode(errors="replace")
    trace=[s for s in log.splitlines() if s.startswith(("BLOCK ","DONE ","RULE ","LOAD "))]
    print(case,*trace,sep="\n")
    if case=="rules":
        expected=["RULE reads=4 rw_denied=3 writable=1 alias=denied char=denied child=ok remount_free=ok cleared=1"]
    else:
        expected=[]
        for i in range(4):
            parent=case in {"parent","both"}
            ro=parent or (case=="children" and i in (1,2))
            value=-1 if ro else 1
            expected.append(f"BLOCK index={i} ro={int(ro)} query=1 commit={value} retained={value} whole={-1 if parent else 1}")
    require(trace[:-1]==expected and trace[-1]=="DONE line=0 error=0" and
            "Linux version 6.1.75-android14" in log and "Restarting system" in log and
            not re.search(r"Kernel panic|unpacking failed|Assertion|BUG:|Oops:",log),case)
