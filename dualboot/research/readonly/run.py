# SPDX-License-Identifier: MIT
"""Only runs a no-disk guest in the previously audited transition lab."""
from pathlib import Path
from hashlib import sha256
import re
import subprocess
import sys

src=Path(__file__).resolve().parent
sys.path.insert(0,str(src))
from fixture import CASES, table

def read(name, pin):
    f=src/name
    if not f.is_file() or f.is_symlink() or sha256(f.read_bytes()).hexdigest()!=pin:
        raise ValueError(name)
    return f.read_text()

read("build.py","0f04ae74c965f8fb3a3dc4f017a22f6838a20ac81db8db5a18c7e132dbf7918e")
from build import check, require, replace
check()
sys.path.insert(0,str(Path.cwd()))
from diskless import archive, check_kernel
gki=check_kernel()
require(len(sys.argv)==2 and re.fullmatch("read[0-9]+",sys.argv[1]),"fresh directory")
out=Path.cwd().parent/sys.argv[1]
out.mkdir()
vm=Path("vm.cc").read_text()
guard=vm[:vm.index("using U =")] + vm[vm.index("static constexpr unsigned roflags"):vm.index("[[noreturn]]")]
(out/"virt.inc").write_text(guard)

base=read("block.cc","c11acc07903e8ac0c207a79e4f1270734b6b78607460fba603d241b6025b571b")
start=base.index("    // Three synthetic")
end=base.index("    handle[0]=node")
# The loop is still backed by a new unlinked tmpfs file. Only the guest's
# generated fixtures are copied into that file, before setting up any loops.
write=r'''    int g=open("/layout",O_RDONLY|O_CLOEXEC|O_NOFOLLOW);
    int data=open("/data.fat",O_RDONLY|O_CLOEXEC|O_NOFOLLOW);
    unsigned char page[unit];
    MUST(g>=0 && data>=0);
    for (int i:{0,1,2,3,4,4095,4089,4090,4091}) {
        MUST(read(g,page,unit)==unit && pwrite(f,page,unit,i*unit)==unit);
    }
    MUST(read(g,page,unit)==0 && !close(g));
    for (int i=0;i<512;++i) {
        MUST(read(data,page,unit)==unit && pwrite(f,page,unit,base[3]+i*unit)==unit);
    }
    MUST(read(data,page,unit)==0 && !close(data));
'''
fixture=base[:start]+write+base[end:base.index("static void protect")]+base[base.index("static int attempt"):base.index("static void exercise")]
fixture=replace(fixture, "    for(int i=1;i<=3;i++) {", """
    if (access("/sys/block/loop0/loop0p1",F_OK)) {
        int error=errno;
        MUST(error==ENOENT);
        for (auto path:{"/sys/block/loop0/loop0p2","/sys/block/loop0/loop0p3"}) {
            int rc=access(path,F_OK), reason=errno;
            MUST(rc<0 && reason==ENOENT);
        }
        return f;
    }
    for(int i=1;i<=3;i++) {""")
(out/"fixture.inc").write_text(fixture)
rules=read("devices.inc","f2306a171118a4a7476a38a59f6205c9fbc339e530d8ae34dda91cf81567cc15")
rules=rules[:rules.index("static void verify_access")]
rules=replace(rules,"The sole permitted writable block node is loop0p3, which",
              "Also allow O_RDWR queries on read-only loop1. Data on loop0p3")
rules=replace(rules,"{ne,3,0,1,259},                         // 10 deny wrong major",
              "{ne,3,0,5,259},                         // 10 other major -> 16")
rules=replace(rules,"{end,0,0,0,0}            // 14","{end,0,0,0,0},           // 14")
rules=replace(rules,"    };\n    static_assert(sizeof(rules)/sizeof(*rules)==16);",
              """        {ne,3,0,1,7},                           // 16 only loop
        {eq,4,0,2,1},                           // 17 and minor 1
        {mov,0,0,0,0},{end,0,0,0,0},
        {mov,0,0,0,1},{end,0,0,0,0}
    };
    static_assert(sizeof(rules)/sizeof(*rules)==22);""")
(out/"policy.inc").write_text(rules)
for name in ("state.h","query.cc"):
    (out/name).write_bytes((src/name).read_bytes())
subprocess.run(["g++","-std=c++20","-Wall","-Wextra","-Werror","-O2","-static","-s",
                "query.cc","-o","init","-lz"],check=True,cwd=out,timeout=45)
program=(out/"init").read_bytes()
print("init",len(program),sha256(program).hexdigest())
fat=out/"data.fat"
with fat.open("xb") as f:
    f.truncate(2*1024*1024)
subprocess.run(["mkfs.fat","--invariant","-S","4096","-s","1","-F","12","-n","DATA",str(fat)],
               check=True, timeout=10)
data=fat.read_bytes()
require(sha256(data).hexdigest()=="4ea28d2829572eda7725d86bc535a1adec5d58977adfb16d82f003f9ce1fb606","fat")
for case in CASES:
    wd=out/case
    wd.mkdir()
    fixture, expected=table(case)
    rows=[(p,0o40755,b"",0,0) for p in ("sys","dev","ram")]
    rows+=[("dev/console",0o20600,b"",5,1),("init",0o100755,program,0,0),
           ("layout",0o100400,fixture,0,0),("data.fat",0o100400,data,0,0)]
    (wd/"rd").write_bytes(archive(rows))
    args=["qemu-system-aarch64","-machine","virt,accel=tcg,gic-version=3,virtualization=off",
          "-cpu","cortex-a710","-nodefaults","-net","none","-display","none","-monitor","none",
          "-serial","file:serial","-m","3072","-no-reboot","-kernel",str(gki),
          "-initrd","rd","-append","console=ttyAMA0 earlycon=pl011,0x09000000 loglevel=6 init=/init panic=1"]
    subprocess.run(args,cwd=wd,timeout=45,check=True)
    log=(wd/"serial").read_bytes().replace(b"\r",b"").decode(errors="replace")
    trace=[s for s in log.splitlines() if s.startswith(("READ ","QUERY ","DONE ","LOAD "))]
    print(case,*trace)
    stats=("QUERY missing-partitions rw_mounts=0 cleanup=2" if case=="primary-crc" else
           "QUERY matches=8 rejected=0 rw_mounts=0 cleanup=2" if expected=="invalid" else
           "QUERY matches=8 rejected=16 rw_mounts=2 cleanup=2")
    require(trace==["READ "+expected,stats,"DONE line=0 error=0"]
            and "Linux version 6.1.75-android14" in log and "Restarting system" in log and
            not re.search(r"Kernel panic|unpacking failed|Assertion|BUG:|Oops:|WARNING: CPU:",log),case)
    print("PASS",case)
