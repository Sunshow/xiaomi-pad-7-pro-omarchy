# SPDX-License-Identifier: MIT
"""Exercise three explicit memory layouts with the pinned GKI in diskless QEMU."""
from hashlib import sha256
from pathlib import Path
import subprocess
import sys
import re

root=Path.cwd()
if not (Path("/.dockerenv").is_file() and root.name.startswith("view-lab") and
        root.parent.name.startswith("bundle-m35.") and Path("/tmp") in root.parents):
    raise ValueError("disposable lab required")

def pinned(name, ref):
    p=Path(name)
    if p.is_symlink() or not p.is_file() or sha256(p.read_bytes()).hexdigest()!=ref:
        raise ValueError(name)
    return p.read_bytes()

pinned("pixels34.py","41e2f19e9b291c2325d971639590481667ad75405e672c0bdca48034506ed85f")
pinned("diskless.py","8953db37a4bd5b4290de7faefc992a11405c3f228645a763a2af3805c641d0c5")
pinned("vendor32.py","750fbf5fe8a59c1e46ab97084f5716d971166b3ff91c8901584e8b3662217e24")
pinned("base.dtb","a935db6e7c4d15400b7a48b1a46355fb2937991bd3bc394ff4cb5a800119c127")
vendor=pinned("vendor.data","a69f3b1fdbbc555686adf47f6537408dea026f5c2cc752388ebb345b046dcd72")
init=pinned("init","d01be540f3dd4668c38736550e2eafba0ec28b3e21a472750b6b9fb679567052")
strip=pinned("strip.bin","06a1860d592cb6cb2430d7bddaa9bb11bdf30f5cb8fb4e7f3b87d06ab3ce1018")
sys.path.insert(0,str(root))
import diskless, pixels34 as sim
kernel=diskless.check_kernel()
# All addresses below are inside QEMU RAM. Direct -kernel normally rewrites /memory.
subprocess.run(["as","-o","virt.o","-"],input=b"""
    mov x0, #0xba000000
    mov x1, xzr
    mov x2, xzr
    mov x3, xzr
    mov x4, #0xb2000000
    br x4
""",check=True)
subprocess.run(["objcopy","-O","binary","virt.o","virt.bin"],check=True)
for label, ranges in {
    "full":[(0x40000000,0x100000000)],
    "split":[(0x40000000,0xe4200000),(0xe4200000,0x100000000)],
    "hole":[(0x40000000,sim.FB),(sim.FB+sim.LENGTH,0x100000000)]}.items():
    folder=root/label
    folder.mkdir()
    text,n=sim.fixture(folder,"ok",vendor,init,strip)
    dt=folder/"view.dtb"
    def put(path,key,kind,*values):
        subprocess.run(["fdtput","-t",kind,dt,path,key,*values],check=True)
    put("/memory@40000000","reg","x",*(f"{v:x}" for a,b in ranges for v in [0,a,0,b-a]))
    put("/chosen","bootargs","s",text)
    for name,value in (("start",0xb8000000),("end",0xb8000000+(folder/"initrd").stat().st_size)):
        put("/chosen","linux,initrd-"+name,"x","0",f"{value:x}")
    image=bytearray(b"\x32\x23\x19\0"*(sim.LENGTH//4))
    image[0xe4200000-sim.FB:0xe4200000-sim.FB+65536]=bytes(65536)
    (folder/"initial").write_bytes(image)
    cmd=sim.BASE+["-machine",sim.MACHINE,"-serial","file:serial","-kernel","../virt.bin",
                  "-qmp","unix:qmp,server=on,wait=off","-S"]
    for path,addr in ((kernel,0xb2000000),("initrd",0xb8000000),("view.dtb",0xba000000),("initial",sim.FB)):
        cmd+=["-device",f"loader,file={path},addr={addr:#x},force-raw=on"]
    result=sim.capture(folder,cmd)
    log=(folder/"serial").read_bytes().replace(b"\r",b"")
    total=sum(b-a for a,b in ranges)//1024
    sim.require(re.search(rb"Memory: \d+K/"+str(total).encode()+rb"K available",log),label+" memory")
    sim.require(len(result)==1 and result[0]==dict(guest=True,reason="guest-reset"),result)
    for sig in (b"MUYU VIEW rc=0 reset=auto",b"Restarting system",b"cfg=a early=a later=a current=a active=b sources=1",
                b"MUYU-FILES fstab=12215 modules=1941 equal=1"):
        sim.require(sig in log,sig)
    sim.require(not any(s in log for s in (b"Kernel panic",b"Assertion",b"unpacking failed",b"WARNING: CPU")),label)
    image[sim.START:sim.START+sim.PIXELS]=strip
    sim.require((folder/"snapshot").read_bytes()==image,label+" pixels")
    print("PASS",label,total,n,sha256(image).hexdigest(),result,flush=True)
    for name in ("initial","snapshot","initrd"):
        (folder/name).unlink()
