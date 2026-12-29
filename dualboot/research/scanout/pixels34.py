# SPDX-License-Identifier: MIT
"""QEMU-only ARM64 GKI display test. No network, hardware or drive attached."""
from hashlib import sha256
from pathlib import Path
import json
import os
import socket
import subprocess
import sys
import time

ROOT = Path.cwd()
FB = 0xe3940000
LENGTH = 0x2b00000
START = 768*3200*4
PIXELS = 512*3200*4
MACHINE = "virt,accel=tcg,gic-version=3,virtualization=off"
BASE = ["qemu-system-aarch64","-cpu","cortex-a710","-smp","1","-m","3072","-nodefaults",
        "-net","none","-display","none","-monitor","none","-no-reboot","-no-shutdown"]
CASES = {"ok":0, "b":2, "conflict":2, "repeated":2, "wrong-model":4, "no-volatile":5,
         "size":5, "address":5, "no-map-absent":5, "no-view":5, "short":9, "existing":10, "other-memory":6, "reverse":2}


def require(ok, why):
    if not ok:
        raise ValueError(why)


def read(path, pin):
    p = Path(path)
    require(p.is_file() and not p.is_symlink(), p)
    data = p.read_bytes()
    require(sha256(data).hexdigest() == pin, p)
    return data


def prepare():
    require(Path("/.dockerenv").is_file() and ROOT.name.startswith("trial") and
            ROOT.parent.name=="panel34" and ROOT.parent.parent.name.startswith("bundle-m34.")
            and Path("/tmp") in ROOT.parents, "disposable container directory only")
    read("diskless.py","8953db37a4bd5b4290de7faefc992a11405c3f228645a763a2af3805c641d0c5")
    read("vendor32.py","750fbf5fe8a59c1e46ab97084f5716d971166b3ff91c8901584e8b3662217e24")
    vendor = read("vendor.data","a69f3b1fdbbc555686adf47f6537408dea026f5c2cc752388ebb345b046dcd72")
    src = read("guest32.cc","fa102ce79ef8225e22a726b9700075c62653787ad61e745518463f9d3b4f1905").decode()
    pixels = read("strip.bin","06a1860d592cb6cb2430d7bddaa9bb11bdf30f5cb8fb4e7f3b87d06ab3ce1018")
    require(len(pixels)==PIXELS and len(vendor)==20026575+205,"sizes")
    sys.path.insert(0,str(ROOT))
    import diskless
    kernel = diskless.check_kernel()
    tag, main = "static void stage(void) {", "int main(void)"
    verify = "    assert(flags[0] == 0x72 && flags[1] == 0x67);"
    require(src.count(tag)==src.count(main)==src.count(verify)==1, "reference")
    src = src.replace(tag, "static bool consistent;\n"+tag)
    src = src.replace(verify, verify+"""
    consistent = attempts==1 && suffix=="_a" && early==suffix && later==suffix &&
                 current==0 && active==1 && is_slot_marked_successful(1);
""")
    src = src.split(main)[0] + r'''
#include "strip.cc"
#include <sys/reboot.h>
int main(void) {
    if (getpid()!=1) return 1;
    int rc=99;
    if (!mount("proc","/proc","proc",MS_RDONLY|MS_NOSUID|MS_NODEV|MS_NOEXEC,nullptr) &&
        get_file("/proc/bootconfig",cfg,sizeof(cfg)) && get_file("/proc/cmdline",cmd,sizeof(cmd))) {
        stage();
        rc=stripe34(consistent && contains(cfg,"androidboot.slot_suffix = \"_a\"\n") &&
                    !strstr(cmd,"androidboot."));
    }
    dprintf(1,"MUYU VIEW rc=%d reset=auto\n",rc);
    reboot(RB_AUTOBOOT);
    return 1;
}
'''
    with open("test.cc","x") as f:
        f.write(src)
    subprocess.run(["g++","-Os","-std=c++17","-Wall","-Wextra","-Werror","-static","-s",
                    "test.cc","-o","init"],check=True)
    init = Path("init").read_bytes()
    subprocess.run(BASE+["-machine",MACHINE+",dumpdtb=base.dtb","-serial","null"],check=True,timeout=10)
    print("init",len(init),sha256(init).hexdigest())
    return kernel, vendor, init, pixels


def fixture(folder, case, vendor, init, pixels):
    import diskless, vendor32
    dst = folder/"view.dtb"
    dst.write_bytes(Path("base.dtb").read_bytes())
    def put(*args):
        subprocess.run(["fdtput",*args],check=True)
    res = "/reserved-memory"
    node = res+"/splash_region"
    put("-c",dst,res)
    for k in ("#address-cells","#size-cells"):
        put("-ti",dst,res,k,"2")
    put(dst,res,"ranges")
    put("-c",dst,node)
    put("-tx",dst,node,"reg","0",f"{FB:x}","0",f"{LENGTH:x}")
    if case!="no-map-absent":
        put(dst,node,"no-map")
    if case!="no-view":
        view = "/pmem@e4200000"
        put("-c",dst,view)
        put("-tx",dst,view,"reg","0","e4400000" if case=="address" else "e4200000",
            "0","1000000" if case=="size" else "800000")
        put("-ts",dst,view,"compatible","pmem-region")
        if case!="no-volatile":
            put(dst,view,"volatile")
    if case=="other-memory":
        other="/pmem@e5000000"
        put("-c",dst,other)
        put("-tx",dst,other,"reg","0","e5000000","0","800000")
        put("-ts",dst,other,"compatible","pmem-region")
        put(dst,other,"volatile")
    if case=="wrong-model":
        put("-ts",dst,"/","model","linux,other")
    rows=[(p,0o40755,b"",0,0) for p in ("sys","dev","proc")]
    if case=="existing":
        rows.append(("dev/viewport",0o100400,b"occupied",0,0))
    strip = pixels[:-1] if case=="short" else pixels
    generic = diskless.archive(rows+[("dev/console",0o20600,b"",5,1),
                                      ("strip",0o100400,strip,0,0), ("init",0o100755,init,0,0)])
    require(0<len(generic)<=2307770,"generic capacity")
    slot = b"b" if case in ("reverse","b") else b"a"
    data = vendor[:-205]+generic.ljust(2307770+2374,b"\0")+vendor32.record(vendor[-205:],slot)
    require(len(data)==22337604,"rd size")
    (folder/"initrd").write_bytes(data)
    extra = {"reverse":"androidboot.slot_suffix=_a ", "conflict":"androidboot.slot_suffix=_b ", "repeated":"androidboot.slot_suffix=_a "}.get(case,"")
    args = "console=ttyAMA0 earlycon=pl011,0x09000000 loglevel=7 init=/init bootconfig "+extra+"lab.pad="
    return args.ljust(1436,"z"), len(generic)


def capture(folder, cmd):
    with subprocess.Popen(cmd,cwd=folder,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,
                          stderr=subprocess.PIPE) as vm:
        try:
            end = time.monotonic()+30
            path = folder/"qmp"
            while not path.exists():
                require(vm.poll() is None and time.monotonic()<end,"no socket")
                time.sleep(.02)
            with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as sock:
                sock.settimeout(25)
                sock.connect(str(path))
                stream=sock.makefile("rb")
                events=[]
                def reply():
                    while True:
                        row=json.loads(stream.readline())
                        if "event" in row:
                            events.append(row)
                        else:
                            return row
                def send(command, **args):
                    sock.sendall((json.dumps(dict(execute=command,arguments=args))+"\n").encode())
                    row=reply()
                    require("return" in row,row)
                    return row["return"]
                require("QMP" in reply(),"QMP greeting")
                send("qmp_capabilities")
                require(not send("query-block"),"unexpected drive")
                send("cont")
                while not any(e["event"]=="SHUTDOWN" for e in events):
                    require(time.monotonic()<end,"no guest reset")
                    send("query-status")
                    time.sleep(.08)
                reason=[e["data"] for e in events if e["event"]=="SHUTDOWN"]
                require(not send("query-status")["running"],"VM still running")
                send("pmemsave",val=FB,size=LENGTH,filename="snapshot")
                send("quit")
                require(vm.wait(timeout=5)==0,"QEMU exit")
                return reason
        finally:
            if vm.poll() is None:
                vm.kill()
                vm.wait()
            error=vm.stderr.read()
            if error:
                print(error.decode(errors="replace")[:400])


def run(case,kernel,vendor,init,pixels):
    folder=ROOT/case
    folder.mkdir()
    args,size=fixture(folder,case,vendor,init,pixels)
    # Use a nonzero background along both edges and under the output.
    # Clear the driver metadata windows before the kernel starts.
    image=bytearray(b"\x32\x23\x19\0"*(LENGTH//4))
    for addr in (0xe4200000,0xe4400000,0xe5000000):
        image[addr-FB:addr-FB+65536]=bytes(65536)
    (folder/"initial").write_bytes(image)
    cmd=BASE+["-device","loader,file=initial,addr=0xe3940000,force-raw=on"]+["-machine",MACHINE,"-serial","file:serial","-kernel",str(kernel),
              "-dtb","view.dtb","-initrd","initrd","-append",args,"-qmp","unix:qmp,server=on,wait=off","-S"]
    reason=capture(folder,cmd)
    log=(folder/"serial").read_bytes().replace(b"\r",b"")
    print(case,size,reason,[r.decode() for r in log.splitlines() if r.startswith(b"MUYU")])
    require(len(reason)==1 and reason[0].get("guest") and reason[0].get("reason")=="guest-reset",reason)
    require(not any(s in log for s in (b"Kernel panic",b"Assertion",b"unpacking failed",b"WARNING: CPU")),case)
    for token in [b"Linux version 6.1.75-android14",b"MUYU-FILES fstab=12215 modules=1941 equal=1",
                  b"MUYU-STAGE force=0 initRecovery=0 fsRecovery=0 mode=0 modules=modules.load fstab=Q ",
                  ("MUYU VIEW rc=%d reset=auto"%CASES[case]).encode(),b"Restarting system"]:
        require(log.count(token)==1,token)
    buf=(folder/"snapshot").read_bytes()
    require(len(buf)==LENGTH, "full backing")
    if case=="ok":
        require(b"cfg=a early=a later=a current=a active=b sources=1" in log, "slot evidence")
        require(buf[START:START+PIXELS]==pixels,"pixel mismatch")
        require(buf[:START]==image[:START] and buf[START+PIXELS:]==image[START+PIXELS:],"outside")
        from PIL import Image
        image=Image.frombytes("RGB",(3200,512),buf[START:START+PIXELS],"raw","BGRX")
        image.resize((1200,192),Image.Resampling.LANCZOS).save("readback.png")
    else:
        require(buf==image,"unexpected pixels")
    print("PASS",case,"backing",len(buf),sha256(buf).hexdigest())
    (folder/"initial").unlink()
    (folder/"snapshot").unlink()
    (folder/"initrd").unlink()


if __name__=="__main__":
    cases=sys.argv[1:] or list(CASES)
    require(set(cases)<=set(CASES) and len(cases)==len(set(cases)),"case")
    inputs=prepare()
    for case in cases:
        run(case,*inputs)
