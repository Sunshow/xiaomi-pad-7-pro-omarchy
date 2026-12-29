# SPDX-License-Identifier: MIT
"""Exercise the non-LAB37 copy checks on synthetic data, never on devices."""
import ctypes as ct
from pathlib import Path
import struct, subprocess, sys
from tempfile import TemporaryDirectory
if not (Path("/.dockerenv").is_file() and Path.cwd().name=="lab" and Path("/tmp") in Path.cwd().parents
        and Path.cwd().parent.name.startswith("bundle-m37.")):
    raise SystemExit("isolated model required")
sys.path.insert(0,str(Path.cwd()))
from disk37 import fixed,require
from hashlib import sha256
code=fixed("target37.c","980b6850f11f359fe495154ea13f6721566b82733950d7f7d005815700b3cdbc").decode()
fixed("base37.inc","e855e1e50b47c0177fc4d4552c242d62b3098003839f441227e811c215ba4f5d")
src=fixed("model37/source.dtb","b102e2fc2912d8bbd2eaa74db0848da7f19f01f9311e75781cf828247ae04c2e")
rd=fixed("model37/source.rd","9d80b60445106b28613e4368a917e93a980e6a36e5d16f12098d324a2cee583c")
init=fixed("view37.lz4","7c2a57ca370f3c9883cab0446d11ae62b4fb638dd53a419306f7a1366632dc69")
def run(root):
    c=root/"pair.c"
    c.write_text(code.replace(r'.section .rdata,\"dr\"',r'.section .rodata,\"a\"')
                 .replace(r'\nend_init37:',r'\n.globl end_init37\nend_init37:'))
    fixed(c,"34f2b70a9deb7fcb3ee2a669583ea1ef619ad4288c88b01e518a237fd2975820")
    lib=root/"pair.so"
    subprocess.run(["cc","-Wall","-Wextra","-O2","-Werror","-I.","-fPIC","-shared","-Wl,-z,defs",
                    "-o",lib,c,"dt-lib/detach.c","dt-lib/retarget.c","-lfdt"],check=True)
    prep=ct.CDLL(str(lib)).prepare37
    prep.argtypes=[ct.c_void_p]*4
    prep.restype=ct.c_int
    for case,expect in {"matched":0,"reordered":0,"empty":4,"total":4,"overlap":4,"kernel":4,
                        "source":4,"initrd":4,"tree":4,"panel":4,"zero":4,"id":3,"extra":3,
                        "psci":4,"collision":4,"phy":2,"suffix":2,"damaged":2}.items():
        dt=root/"in.dtb"
        dt.write_bytes(src)
        def put(path,k,t,*values):
            subprocess.run(["fdtput","-p","-t",t,dt,path,k,*values],check=True)
        # Only the number of rows and sum are observed. Addresses here are
        # invented, other than the five spans whose coverage we are testing.
        banks=[(0x80000000,0x80000000)]+[(0x100000000+i*0x18000000,0x16000000) for i in range(16)]
        banks[-1]=(banks[-1][0],0x1e379d800-sum(x[1] for x in banks[:-1]))
        if case=="total":banks[-1]=(banks[-1][0],banks[-1][1]+4096)
        if case=="overlap":banks[2]=banks[1]
        if case in ("kernel","source","initrd","tree","panel"):
            hole=dict(kernel=0xb2000000,source=0xb6000000,initrd=0xb8000000,tree=0xba000000,panel=0xe3940000)[case]
            banks=[(0x80000000,hole-0x80000000),(hole+4096,0x100000000-hole-4096)]+banks[2:]
            banks[-1]=(banks[-1][0],0x1e379d800-sum(x[1] for x in banks[:-1]))
        if case!="empty":banks.append((0 if case=="zero" else 0x81234000,0))
        if case=="reordered":banks.reverse()
        put("/memory@40000000","reg","x",*(f"{v:x}" for pair in banks for x in pair for v in (x>>32,x&0xffffffff)))
        if case=="id":put("/","qcom,board-id","x","8","1")
        if case=="extra":put("/","qcom,pmic-id-size","x","2")
        if case=="psci":put("/soc/psci","method","s","hvc")
        if case=="collision":put("/another","compatible","s","pmem-region")
        if case=="phy":put("/soc/ufsphy_mem@1d80000","status","s","disabled")
        raw=bytearray(dt.read_bytes().ljust(len(src),b"\0"))
        struct.pack_into(">I",raw,4,len(raw))
        if case=="damaged":raw[0]^=1
        data=rd if case!="suffix" else rd[:-1]+bytes([rd[-1]^1])
        a=ct.create_string_buffer(bytes(raw))
        b=ct.create_string_buffer(data)
        dst=ct.create_string_buffer(data)
        buf=ct.create_string_buffer(2<<20)
        result=prep(a,buf,b,dst)
        require(result==expect,f"{case}: got {result}, want {expect}")
        require(a.raw[:-1]==raw and b.raw[:-1]==data,"source changed")
        if not result:
            out=dst.raw[:-1]
            require(out[:22336719]==init.ljust(22336719,b"\0") and
                    out[-885:].count(b"androidboot.slot_suffix=_a")==1,"archive")
            sealed=root/"target.dtb"
            sealed.write_bytes(buf.raw[:struct.unpack_from(">I",buf,4)[0]])
            def get(p,k,t="s"):
                return subprocess.check_output(["fdtget","-t",t,sealed,p,k]).decode().strip()
            require(get("/chosen","bootargs")=="muyu.diskless=37 bootconfig init=/init panic=8 "
                    "clk_ignore_unused pd_ignore_unused regulator_ignore_unused","params")
            for path in ("ufshc@1d84000","ufsphy_mem@1d80000"):
                require(get("/soc/"+path,"status")=="disabled",path)
            require(get("/pmem@e4200000","reg","x")=="0 e4200000 0 800000" and
                    get("/pmem@e4200000","volatile","x")=="" and
                    get("/reserved-memory/original@b6000000","no-map","x")=="","guard")
            print("target",sha256(out).hexdigest())
        print("PASS",case,result)
with TemporaryDirectory() as tmp:
    run(Path(tmp))
