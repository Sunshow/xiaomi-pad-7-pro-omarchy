# SPDX-License-Identifier: MIT
"""Guarded original GKI guest with copied read-only files and invented disks."""
import hashlib, re, struct, subprocess, sys
from pathlib import Path
root=Path.cwd()
def check(ok,why):
    if not ok:raise ValueError(why)
check(root.name=="vm" and Path("/.dockerenv").exists() and root.parent.name.startswith("bundle-m42.") and
      Path("/tmp") in root.parents and len(sys.argv)==2 and re.fullmatch("run[0-9]+",sys.argv[1]),"lab")
def digest(x):return hashlib.sha256(x).hexdigest()
def load(name,pin):
    p=Path(name)
    check(p.is_file() and not p.is_symlink(),name)
    b=p.read_bytes()
    check(digest(b)==pin,name)
    return b

load("diskless.py","8953db37a4bd5b4290de7faefc992a11405c3f228645a763a2af3805c641d0c5")
load("guard.inc","234f3397a046284101b7567446c81b0be112f15f4817577c86ea6f1f5158770e")
sys.path.insert(0,str(root))
from diskless import archive,check_kernel
gki=check_kernel()
out=root/sys.argv[1]
out.mkdir()
def ro(name,data):return (name,0o100400,data,0,0)
files=[]
lists={"s":[],"v":[]}
manifest=load("../programs.sha256","434bea0d06faee63249c225e356f8000d879cdf8ee151c45edf51aa6dce1f2ce")
for line in manifest.decode().splitlines():
    pin,n=line.split()
    name=n.removeprefix("system__").replace("__","@")
    lists["s" if n.startswith("system__") else "v"].append(name)
    files.append(ro("input/"+name,load("../files/"+n,pin)))
files+=[ro(k+"list",("\n".join(v)+"\n").encode()) for k,v in lists.items()]
early=load("first-stage.fstab","c869b5b794f0cd1bb907a2798919a50a1ccb5b5e31e112b486ae548ee4c8c15f")
files.append(ro("first_stage_ramdisk/fstab.qcom",early))
heads=[]
for i,sectors in enumerate((131072,413696,8192)):
    file=out/f"{i}.img"
    with file.open("xb") as f:f.truncate(sectors*512)
    if i<2:
        cmd=(["mkfs.ext4","-q","-b","4096","-E","lazy_itable_init=0,lazy_journal_init=0"] if not i else
             ["mkfs.fat","--invariant","-F","16","-S","4096","-s","4"])
        subprocess.run(cmd+[str(file)],check=True,timeout=25)
    else:
        boot=bytearray(4096*5)
        boot[:11]=b"\xeb\x3c\x90TEST    "
        struct.pack_into("<HBHBHHBHHHII",boot,11,4096,4,1,2,512,16384,0xf8,3,32,64,0,0)
        boot[54:62]=b"FAT16   "
        boot[510:512]=b"\x55\xaa"
        for offset in (4096,16384):boot[offset:offset+4]=b"\xf8\xff\xff\xff"
        with file.open("r+b") as f:f.write(boot)
    pages=bytearray()
    with file.open("rb") as f:
        heads.append('{"synthetic",0,0,%d,"%s"},'%(sectors,digest(f.read(4096))))
        f.seek(0)
        for k in range(sectors//8):
            page=f.read(4096)
            if page!=bytes(4096):pages+=struct.pack("<I",k)+page
    files.append(ro("pages"+str(i),bytes(pages)))
(out/"heads.inc").write_text("\n".join(heads)+"\n")
for p in ("lab.cc","mounts.h","selection.cc","selection.h","guard.inc","reference.inc","vendor.inc","files.inc"):
    (out/p).write_bytes(Path(p).read_bytes())
subprocess.run(["g++","-std=c++20","-Wall","-Wextra","-Werror","-DOPENSSL_API_COMPAT=0x10100000L",
                "-Os","-static","-s","lab.cc","selection.cc","-lz","-lcrypto","-o","init"],cwd=out,check=True)
program=(out/"init").read_bytes()
print("lab",len(program),digest(program))
dirs="sys dev proc ram tree tree/vendor tree/system first_stage_ramdisk input".split()
common=[(p,0o40755,b"",0,0) for p in dirs]+[("dev/console",0o20600,b"",5,1),("init",0o100755,program,0,0)]
for case,code,count in [("bounds",0,1),("normal",0,3),("different",671,2),("stop",645,1),("flags",602,0),("slot",601,0),
                        ("duplicate",601,0),("cmd",601,0),("fstab",606,0),("vendor",621,0),("system",628,0)]:
    wd=out/case
    wd.mkdir()
    rows=common+[ro("case",case.encode())]
    for path,mode,b,x,y in files:
        if path=={"fstab":"first_stage_ramdisk/fstab.qcom","vendor":"input/etc@fstab.qcom",
                  "system":"input/bin@vold"}.get(case):
            b=b[:-1]+bytes([b[-1]^1])
        rows.append((path,mode,b,x,y))
    config=(b"androidboot.hardware=qcom\nandroidboot.hardware.sku=lab\nandroidboot.fstab_suffix=default\n"
            b"androidboot.force_normal_boot=0\nandroidboot.slot_suffix=_a\n")
    if case=="slot":config=config.replace(b"_a",b"_b")
    if case=="duplicate":config+=b"androidboot.slot_suffix+=_a\n"
    rd=archive(rows)+config+struct.pack("<II",len(config),sum(config))+b"#BOOTCONFIG\n"
    (wd/"rd").write_bytes(rd)
    args=["qemu-system-aarch64","-machine","virt,accel=tcg,gic-version=3,virtualization=off",
          "-cpu","cortex-a710","-nodefaults","-net","none","-display","none","-monitor","none",
          "-serial","file:serial","-m","3072","-no-reboot","-kernel",str(gki),"-initrd","rd",
          "-append","console=ttyAMA0 earlycon=pl011,0x09000000 loglevel=7 init=/init bootconfig panic=1 "+
          ("androidboot.slot_suffix=_b" if case=="cmd" else "")]
    subprocess.run(args,cwd=wd,check=True,timeout=45)
    log=(wd/"serial").read_text(errors="replace")
    lines=[x for x in log.splitlines() if x.startswith(("RESULT42 ","END42 "))]
    print(case,*lines,flush=True)
    check(len(lines)==2 and lines[0]==f"RESULT42 code={code}" and lines[1].startswith("END42 line=0 ") and
          f"mounts={count} unmount={count} released={count} clean=0" in lines[1] and
          "Restarting system" in log and "Linux version 6.1.75-android14" in log and
          not re.search(r"BUG:|panic -|Oops:|WARNING: CPU:|unpacking failed",log),case)
    if count:check("fields=1,8,1,1,2,3 files=12 " in lines[1],case)
    if case=="bounds":
        evidence="BOUNDS42 devices=2 declared=67108864 actual=4194304 last=4096 cross=4096 at=0 beyond=0"
        check(log.count(evidence)==1,"boundary evidence")
        print(evidence)
    print("PASS",case)
