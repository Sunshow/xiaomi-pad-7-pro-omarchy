# SPDX-License-Identifier: MIT
"""Exercise three explicit memory layouts with the pinned GKI in diskless QEMU."""
from hashlib import sha256
from pathlib import Path
import subprocess
import sys
import re

root=Path.cwd()
if not (Path("/.dockerenv").is_file() and root.name.startswith("diskless") and
        root.parent.name.startswith("bundle-m37.") and Path("/tmp") in root.parents):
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
vendor=bytes(20026575)+Path("prefix").read_bytes()
import zlib
if len(vendor)!=20026780 or zlib.crc32(vendor[-205:])!=0x5d186de7:
    raise ValueError("prefix")
archive=pinned("view37.lz4","7c2a57ca370f3c9883cab0446d11ae62b4fb638dd53a419306f7a1366632dc69")
init=pinned("init","384163da8d7e7089564a53eec75b410e8df99bd899592ae3dc5b13006f15f3a8")
strip=pinned("strip.bin","6bad2c4562093eda94f18874c9a369061c938e8843afa0ce01531ae5396124ad")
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
    "wrong-model":[(0x40000000,0x100000000)],
    "ufs":[(0x40000000,0x100000000)],
    "bad-guard":[(0x40000000,0x100000000)],
    "untagged":[(0x40000000,0x100000000)],
    "b":[(0x40000000,0x100000000)],
    "conflict":[(0x40000000,0x100000000)],
    "no-view":[(0x40000000,0x100000000)],
    "split":[(0x40000000,0xe4200000),(0xe4200000,0x100000000)],
    "hole":[(0x40000000,sim.FB),(sim.FB+sim.LENGTH,0x100000000)]}.items():
    folder=root/label
    folder.mkdir()
    text,n=sim.fixture(folder,label if label in ("b","conflict","no-view") else "ok",vendor,init,strip)
    data=(folder/"initrd").read_bytes()
    sim.require(n==len(archive) and data[20026575:20026575+n]==archive,"pinned generic")
    (folder/"initrd").write_bytes(archive.ljust(22336719,b"\0")+data[-885:])
    dt=folder/"view.dtb"
    def put(path,key,kind,*values):
        subprocess.run(["fdtput","-t",kind,dt,path,key,*values],check=True)
    put("/memory@40000000","reg","x",*(f"{v:x}" for a,b in ranges for v in [0,a,0,b-a]))
    def add(node,k,kind,*values):
        subprocess.run(["fdtput","-p","-t",kind,dt,node,k,*values],check=True)
    if label!="wrong-model":
        add("/","model","s","Qualcomm Technologies, Inc. Muyu based on SM8635")
    add("/","compatible","s","qcom,cliffs-mtp","qcom,cliffs","qcom,mtp")
    add("/","qcom,msm-id","x","282","10000","278","10000","283","10000","266","10000")
    add("/","qcom,board-id","x","8","0")
    add("/soc/ufshc@1d84000","status","s","okay" if label=="ufs" else "disabled")
    add("/soc/ufsphy_mem@1d80000","status","s","disabled")
    guard="/reserved-memory/original@b6000000"
    add(guard,"reg","x","0","b6000000","0","2000000")
    if label!="bad-guard": add(guard,"no-map","x")
    if label!="untagged": text="muyu.diskless=37 "+text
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
    ok=label in ("full","split","hole")
    rc="1 display=0" if ok else "1 display=5" if label=="no-view" else "1 display=4" if label in ("wrong-model","ufs","bad-guard") else "0 display=2"
    for sig in (("DISKLESS37 input="+rc).encode(),b"Restarting system"):
        sim.require(sig in log,sig)
    sim.require(not any(s in log for s in (b"Kernel panic",b"Assertion",b"unpacking failed",b"WARNING: CPU")),label)
    if ok: image[sim.START:sim.START+sim.PIXELS]=strip
    sim.require((folder/"snapshot").read_bytes()==image,label+" pixels")
    print("PASS",label,total,n,sha256(image).hexdigest(),result,flush=True)
    for name in ("initial","snapshot","initrd"):
        (folder/name).unlink()
