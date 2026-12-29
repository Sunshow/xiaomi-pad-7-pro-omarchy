# SPDX-License-Identifier: MIT
"""One disposable VM per scenario. No disks and no device passthrough."""
from pathlib import Path
import sys,subprocess,re,base64,json,hashlib
root=Path.cwd()
if not (root.name=="probe" and root.parent.name.startswith("bundle-m40.") and
        Path("/tmp") in root.parents and Path("/.dockerenv").is_file()):
    raise SystemExit("lab required")
sys.path.insert(0,str(root))
def pin(n,h):
    b=Path(n).read_bytes()
    if hashlib.sha256(b).hexdigest()!=h:raise ValueError(n)
    return b
pin("gki.raw","276924ebf7ce7594dadb2fea9bae554ec8ebd9447b67d091c99840c0da80ecd1")
pin("diskless.py","8953db37a4bd5b4290de7faefc992a11405c3f228645a763a2af3805c641d0c5")
pin("plan.h","ed8c2e071285d2d35300cbc53353eee09673bd960350797caddc7acc91f46754")
pin("manifest.h","01e4445e84196ebd6b4d8ac6d8430a1e38f0b1a9e5841ea4c8944299af60e154")
from diskless import archive
lp=pin("lp.bin","615d12f0942455a9ac491085c7172edf79775484fc4719d3d35c400821e039be")
pg=json.loads(pin("pages.json","235304ad2ac15221b2b4a5938fce21b1d14ddf3de298d62b44a7d2e368b9e01e"))
pages={int(k):base64.b64decode(v,validate=True) for p in pg.values() for k,v in p["pages"].items()}
data=lp+b"".join(pages[k] for k in sorted(pages))
assert len(data)==128*4096 and re.fullmatch("run[0-9]+",sys.argv[1])
base=Path(sys.argv[1])
base.mkdir()
tests={"normal":0,"occupied":516,"lp":490,"edge":532,"interrupt":504,
       "directory":542,"mount":541,"offset":518,"readonly":522,"cross":534}
mutations={"directory":("if (k==total || seen[k])","if (index==6 || k==total || seen[k])"),
           "mount":('"erofs",flags','"unavailable",flags'),
           "offset":('id.c_str(),r.physical);','id.c_str(),r.physical+8);'),
           "readonly":("ro!=1 || ioctl(fd,BLKGETSIZE64","ro!=2 || ioctl(fd,BLKGETSIZE64"),
           "cross":("if (!expected(buf,prev.physical","buf[0]^=1; if (!expected(buf,prev.physical")}
for mode in sys.argv[2:] or tests:
    folder=base/mode
    folder.mkdir()
    source=Path("volumes.h").read_text()
    if mode in mutations:
        a,b=mutations[mode]
        assert source.count(a)==1
        source=source.replace(a,b)
    (folder/"volumes.h").write_text(source)
    (folder/"guest.cc").write_bytes(Path("guest.cc").read_bytes())
    subprocess.run(["g++","-std=c++20","-Wall","-Wextra","-Werror","-Os","-static","-s",
                    "-I.",folder/"guest.cc","-lz","-o",folder/"init"],check=True,timeout=35)
    init=(folder/"init").read_bytes()
    rows=[(s,0o40755,b"",0,0) for s in ("dev","sys","ram")]
    rows+=[("dev/console",0o20600,b"",5,1),("init",0o100755,init,0,0),
           ("mode",0o100400,mode.encode(),0,0),("content",0o100400,data,0,0)]
    (folder/"rd").write_bytes(archive(rows))
    args=["qemu-system-aarch64","-machine","virt,accel=tcg,gic-version=3,virtualization=off",
          "-cpu","cortex-a710","-nodefaults","-net","none","-display","none","-monitor","none",
          "-serial","file:serial","-m","2048","-no-reboot","-kernel",str(root/"gki.raw"),
          "-initrd","rd","-append","console=ttyAMA0 earlycon=pl011,0x09000000 loglevel=7 init=/init panic=1"]
    subprocess.run(args,cwd=folder,check=True,timeout=35)
    log=(folder/"serial").read_bytes().replace(b"\r",b"").decode()
    lines=[s for s in log.splitlines() if s.startswith("MODEL40 ")]
    print(*lines,sep="\n")
    assert len(lines)==1 and "Kernel panic" not in log and "Linux version 6.1.75-android14" in log
    assert "Restarting system" in log and f"MODEL40 {mode} code={tests[mode]} " in lines[0]
    fields=dict(re.findall(r"([a-z]+)=(\d+)",lines[0]))
    assert fields["cleanup"]=="0" and fields["post"]=="1" and fields["mounts"]==fields["unmount"]
    if mode=="normal":
        assert lines[0].endswith("lp=98 maps=8 rows=15 ro=8 edges=30 cross=7 mounts=8 names=103 unmount=8 removed=8 cleanup=0 post=1")
    if mode=="interrupt":assert fields["removed"]=="5"
    if mode=="directory":assert fields["removed"]=="7"
    print("PASS",mode)
