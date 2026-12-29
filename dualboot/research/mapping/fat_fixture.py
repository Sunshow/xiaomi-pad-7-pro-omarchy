# SPDX-License-Identifier: MIT
"""Test the observed FAT geometry using invented payloads in disposable RAM only."""
import hashlib,struct,subprocess,sys
from pathlib import Path
root=Path.cwd()
if not (__debug__ and root.name=="probe" and root.parent.name.startswith("bundle-m40.") and
        Path("/tmp") in root.parents and Path("/.dockerenv").is_file()):
    raise SystemExit("lab only")
for f,h in (("gki.raw","276924ebf7ce7594dadb2fea9bae554ec8ebd9447b67d091c99840c0da80ecd1"),
            ("diskless.py","8953db37a4bd5b4290de7faefc992a11405c3f228645a763a2af3805c641d0c5")):
    assert hashlib.sha256(Path(f).read_bytes()).hexdigest()==h
sys.path.insert(0,str(root))
from diskless import archive
from fat_bounds import inspect_fat
image=bytearray(4194304)
image[:3]=b"\xeb\x3c\x90"
image[3:11]=b"TEST    "
struct.pack_into("<HBHBHHBHHHII",image,11,4096,4,1,2,512,16384,0xf8,3,32,64,0,0)
image[54:62]=b"FAT16   "
image[510:512]=b"\x55\xaa"
def put(b,k,v):
    for off in (4096,16384):struct.pack_into("<H",b,off+2*k,v)
put(image,0,0xfff8)
put(image,1,0xffff)
for k in range(2,104):
    put(image,k,k+1 if k!=103 else 0xffff)
    at=45056+16384*(k-2)
    image[at:at+16384]=bytes([k])*16384
root_off=7*4096
struct.pack_into("<11sB14xHI",image,root_off,b"TEST    BIN",32,2,102*16384)
for key in ("nominal","table","tail","cycle","short","unlinked","range","size","declaration"):
    b=image.copy()
    if key=="table":b[4096+4]^=1
    if key=="tail":put(b,103,255)
    if key=="cycle":put(b,103,2)
    if key=="short":put(b,102,0xffff)
    if key=="unlinked":put(b,110,0xffff)
    if key=="range":put(b,255,0xffff)
    if key=="size":struct.pack_into("<I",b,root_off+28,103*16384)
    if key=="declaration":struct.pack_into("<H",b,19,16385)
    def get(off,n):
        assert off+n<=45056
        return bytes(b[off:off+n])
    try:v=inspect_fat(get,len(b))
    except ValueError as e:
        assert key!="nominal"
        print("PASS rejected",key,str(e))
    else:
        assert key=="nominal" and v["allocated"]==102 and v["end"]==1716224
        print("PASS synthetic",v)
out=root/"fat-test"
out.mkdir()
subprocess.run(["g++","-std=c++20","-Os","-Wall","-Wextra","-Werror","-static","-s",
                "fat_guest.cc","-o",out/"init"],check=True,timeout=45)
rows=[(s,0o40755,b"",0,0) for s in ("dev","sys","mnt")]
rows.extend([("dev/console",0o20600,b"",5,1),("init",0o100755,(out/"init").read_bytes(),0,0),
             ("synthetic",0o100400,bytes(image),0,0)])
(out/"rd").write_bytes(archive(rows))
args=["qemu-system-aarch64","-machine","virt,accel=tcg,gic-version=3,virtualization=off",
      "-cpu","cortex-a710","-nodefaults","-net","none","-display","none","-monitor","none",
      "-serial","file:serial","-m","1536","-no-reboot","-kernel",str(root/"gki.raw"),
      "-initrd","rd","-append","console=ttyAMA0 earlycon=pl011,0x09000000 loglevel=7 init=/init panic=1"]
subprocess.run(args,cwd=out,check=True,timeout=30)
log=(out/"serial").read_text()
print(*[s for s in log.splitlines() if "FAT" in s],sep="\n")
assert ("Linux version 6.1.75-android14" in log and "FATCHECK line=0 errno=0" in log and
        "FATCHECK readonly=1 clusters=102 end=1716224" in log and "Restarting system" in log
        and "Kernel panic" not in log and "I/O error" not in log)
print("PASS synthetic GKI read-only vfat mount, content and cleanup")
