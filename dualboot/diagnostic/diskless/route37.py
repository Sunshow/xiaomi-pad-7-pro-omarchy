# SPDX-License-Identifier: MIT
"""QEMU-only end-to-end menu tests. Two read-only FAT files. No USB passthrough."""
from pathlib import Path
import json, struct, subprocess, sys, time, zlib
from tempfile import TemporaryDirectory
from PIL import Image

if (not Path("/.dockerenv").exists() or Path.cwd().name!="lab" or Path("/tmp") not in Path.cwd().parents
    or not Path.cwd().parent.name.startswith("bundle-m37.")):
    raise SystemExit("isolated model only")
sys.path.insert(0,str(Path.cwd()))
from disk37 import fixed, TABLET, MACHINE, EMPTY, require
from pack import make_disk,verify_disk
from handoff_m36 import kernel, start_pc, EFI, START
FB=0xe3940000
source=Path("model37")
fixed(EFI,"d2d1228a664adbaed2148c2661e30c930af9bf09f03b6d5aa2a8bbc9cb5cab43")
fixed(source/"panel.efi","f87ba6c0de1ed0cc2e6f28efdac9e4def3371f638a3a73ddf0013f9c303647f9")
rd=fixed(source/"source.rd","9d80b60445106b28613e4368a917e93a980e6a36e5d16f12098d324a2cee583c")
dt=fixed(source/"source.dtb","b102e2fc2912d8bbd2eaa74db0848da7f19f01f9311e75781cf828247ae04c2e")
report=fixed("entry37.report","e156b6c9066b49892a038c44712378f70ae7f3ea6c19ec0805aad00c925bd712")
pixels=fixed("../diskless/strip.bin","6bad2c4562093eda94f18874c9a369061c938e8843afa0ce01531ae5396124ad")
modes={"default","select","cancel","navigation","profile","damage","tablet","bad-option","bad-archive"}
case=sys.argv[1]
require(case in modes,"case")
out=Path(sys.argv[2])
out.mkdir()
tablet=case=="tablet"
disk=fixed("tablet37.fat" if tablet else "machine37.fat",TABLET if tablet else MACHINE)
if case=="bad-option":
    key=b'default = "omarchy"'
    require(disk.count(key)==1,"default")
    disk=disk.replace(key,b'default = "reset"  ')
if case=="bad-archive":
    archive=fixed("view37.lz4","7c2a57ca370f3c9883cab0446d11ae62b4fb638dd53a419306f7a1366632dc69")
    disk=disk.replace(archive,archive[:-1]+bytes([archive[-1]^1]))
if case=="profile":
    key=b"Muyu based on SM8635"
    require(dt.count(key)==1,"name")
    dt=dt.replace(key,key.replace(b"Muyu",b"Fail"))
msg=bytearray(report)
struct.pack_into("<II",msg,112,zlib.crc32(dt),zlib.crc32(rd))
require(disk.count(EMPTY)==1,"record")
disk=disk.replace(EMPTY,msg)
if case=="damage":rd=rd[:-1]+bytes([rd[-1]^1])

def run(wd):
    files={str(source/"panel.efi"):"BOOT/BOOTAA64.EFI"}
    make_disk(wd/"boot.fat",files,24<<20)
    verify_disk(wd/"boot.fat",files)
    (wd/"data.fat").write_bytes(disk)
    (wd/"rd").write_bytes(rd)
    (wd/"dt").write_bytes(dt)
    args=["qemu-system-aarch64","-M","virt,accel=tcg,acpi=on,gic-version=3,virtualization=on",
          "-cpu","cortex-a710","-m","3072","-bios",EFI,"-net","none","-no-reboot","-no-shutdown",
          "-display","none","-serial","file:serial","-monitor","none","-qmp","stdio",
          "-device","qemu-xhci","-device","usb-kbd","-d","in_asm","-D","trace",
          "-dfilter","0xffff800000000000..0xffffffffffffffff",
          "-device","loader,file=dt,addr=0xb68b0000,force-raw=on",
          "-device","loader,file=rd,addr=0xb6ab1000,force-raw=on"]
    for name in ("boot","data"):
        args+=["-drive",f"if=none,id={name},file={name}.fat,format=raw,readonly=on",
               "-device","virtio-blk-pci,drive="+name]
    serial=wd/"serial"
    pos=0
    events=[]
    def command(op,**kwargs):
        vm.stdin.write(json.dumps({"execute":op,"arguments":kwargs})+"\n")
        vm.stdin.flush()
        while True:
            row=json.loads(vm.stdout.readline())
            if "event" in row: events.append(row)
            else:
                require("return" in row,str(row))
                return row["return"]
    def snap(addr,n,va=False):
        if addr>=1<<63:addr-=1<<64
        command("memsave" if va else "pmemsave",val=addr,size=n,filename="snap")
        data=(wd/"snap").read_bytes()
        require(len(data)==n,"short read")
        return data
    def frame(label):
        time.sleep(.48)
        img=Image.frombytes("RGB",(3200,2136),snap(FB,3200*2136*4),"raw","BGRX")
        img.resize((1200,801),Image.Resampling.LANCZOS).save(out/(label+".png"))
    def wait(text,seconds=10):
        nonlocal pos
        deadline=time.monotonic()+seconds
        while vm.poll() is None and time.monotonic()<deadline:
            data=serial.read_bytes() if serial.exists() else b""
            off=data.find(text.encode(),pos)
            if off>=0:
                print("observed",text,flush=True)
                pos=off+len(text)
                return
            if b"Kernel panic" in data or (case=="select" and b"muyu: StartImage:" in data):break
            time.sleep(.05)
        raise ValueError("missing "+text)
    def key(name,result):
        command("human-monitor-command",**{"command-line":"sendkey "+name})
        wait("muyu: "+result)
        time.sleep(.2)
    def unchanged():
        require(snap(0xb68b0000,len(dt))==dt and snap(0xb6ab1000,len(rd))==rd,"B changed")
        require(snap(0xb6001000,8)==struct.pack("<Q",0x51454d5552535631),"guard")
        print("original B and guard intact",flush=True)
    def linux():
        image=kernel("el2")
        deadline=time.monotonic()+28
        base=None
        while time.monotonic()<deadline:
            time.sleep(.06)
            if not base:
                with (wd/"trace").open("rb") as f:pc=start_pc(f.read(4<<20),image[START:START+16],START)
                if not pc:continue
                base=pc-START
                command("stop")
                pa=(base-int.from_bytes(snap(base+0x1bc3000,8,True),"little"))%(1<<64)
                require(0x40000000<=pa<=0x100000000-0x3e30000 and pa%0x200000==0,"base")
                for off,n in [(0x1734d08,218),(0x3c15f03,53),(0x1c70cac,84)]:
                    require(snap(pa+off,n)==image[off:off+n],"kernel identity")
                unchanged()
                command("cont")
            data=snap(pa+0x3c88128,1<<17)
            if b"Kernel panic" in data:raise ValueError("Linux panic")
            if b"Run /init as init process" in data:
                require(b"#M36 SMP" in data,"Linux banner")
                print("Linux M36 banner, notes, init",flush=True)
                return
        raise ValueError("no Linux init")
    with subprocess.Popen(args,cwd=wd,stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True) as vm:
        try:
            require("QMP" in json.loads(vm.stdout.readline()),"QMP")
            command("qmp_capabilities")
            wait("config: 5 entries",30)
            if case=="bad-option":
                time.sleep(17)
                log=serial.read_bytes()
                require(b"muyu: picker" not in log and b"boot: starting" not in log,"bad config accepted")
                require(snap(FB+0x1b00000,4)==bytes(4),"unexpected exit")
                print("PASS",case)
                return
            wait("muyu: picker 3200x2136 timeout 15")
            start=time.monotonic()
            frame("default")
            if case=="default":
                wait("muyu: start 0",28)
                require(time.monotonic()-start>=14.7,"short timer")
            else:
                if case=="navigation":
                    for index in [3,2,1,4,0]:key("up",f"selected {index}")
                key("down","selected 4")
                frame("gki")
                key("ret","confirm 4")
                frame("confirm")
                require(snap(FB+0x1b00000,4)==bytes(4),"no early exit")
                if case in ("cancel","navigation"):
                    key("up","cancel diskless")
                    wait("muyu: selected 0")
                    if case=="cancel":
                        time.sleep(15.5)
                        require(b"muyu: start " not in serial.read_bytes(),"cancel resumed")
                    key("ret","start 0")
                else:
                    key("ret","start 4")
                    if case!="select":
                        expected={"tablet":"3704","damage":"3703","profile":"3723","bad-archive":"3705"}[case]
                        wait("muyu: StartImage:",15)
                        wait("("+expected+")")
                        wait("muyu: picker 3200x2136 timeout 0")
                        frame("refused")
                        unchanged()
                        require(snap(FB+0x1b00000,4)==bytes(4),"early exit")
                        if tablet:
                            print("PASS",case,"board rejects virtual EFI map")
                            return
                        key("ret","start 0")
            if case=="select":
                for text in ["Linux version 6.1.75-android14", "Run /init as init process",
                             "DISKLESS37 input=1 display=0"]:
                    wait(text,18)
                command("stop")
                unchanged()
                require(snap(FB+3200*768*4,len(pixels))==pixels,"GKI strip")
                frame("success")
                command("cont")
                wait("Restarting system",14)
                for _ in range(100):
                    if not command("query-status")["running"]:break
                    time.sleep(.1)
                require(any(e["event"]=="SHUTDOWN" and e["data"]==dict(guest=True,reason="guest-reset")
                            for e in events),"not a guest reset")
            else:linux()
            log=serial.read_bytes()
            require(log.count(b"muyu: start 0")==int(case!="select") and
                    log.count(b"muyu: start 4")==int(case not in ("default","cancel","navigation")) and
                    log.count(b"DISKLESS37")==int(case=="select") and b"Kernel panic" not in log and
                    b"Initramfs unpacking failed" not in log and snap(FB+0x1b00000,4)==b"7SXE","wrong boot")
            print("PASS",case)
        finally:
            if vm.poll() is None:vm.terminate()
            vm.wait(timeout=10)
            if serial.exists():
                (out/"serial.log").write_bytes(serial.read_bytes().replace(b"\r",b""))
                print("last",serial.read_bytes().splitlines()[-4:])

with TemporaryDirectory() as wd:
    run(Path(wd))
