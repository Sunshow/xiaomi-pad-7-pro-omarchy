# SPDX-License-Identifier: MIT
"""Disposable EFI model, no real devices. The preloaded B archive is never executed."""
from pathlib import Path
from hashlib import sha256
import struct, subprocess,sys,zlib
sys.path.insert(0,str(Path.cwd()))
from disk37 import fixed,require
require(Path("/.dockerenv").exists() and Path.cwd().parent.name.startswith("bundle-m37.") and
        Path.cwd().name=="lab" and Path("/tmp") in Path.cwd().parents,"lab")
fixed("mixed36.py","403abc55e423ffedc4978de0560511313af161d75a9bb44ab441c8c830b214bb")
fixed("../diskless/vendor32.py","750fbf5fe8a59c1e46ab97084f5716d971166b3ff91c8901584e8b3662217e24")
import mixed36
sys.path.insert(0,str(Path("../diskless").resolve()))
import vendor32
payload=sys.stdin.buffer.read(22334551)
require(len(payload)==22334550 and [zlib.crc32(x) for x in (payload[:20026575],payload[20026575:-205],
    payload[-205:])]==[0x458cb6d8,0xf686d27f,0x5d186de7],"source")
orig=payload[:-205]+bytes(2374)+vendor32.record(payload[-205:],b"b")
require(len(orig)==22337604,"rd")
root=Path("model37")
root.mkdir()
(root/"source.rd").write_bytes(orig)
dt=root/"source.dtb"
# EFI with ACPI uses a GED instead of PL061. Match the actual virtual
# devices and GIC, without importing per-run random properties.
from handoff_m36 import EFI
fixed(EFI,"d2d1228a664adbaed2148c2661e30c930af9bf09f03b6d5aa2a8bbc9cb5cab43")
subprocess.run(["qemu-system-aarch64","-M","virt,accel=tcg,acpi=on,gic-version=3,"
                "virtualization=on,dtb-randomness=off,dumpdtb=board.dtb","-cpu","cortex-a710",
                "-m","3072","-bios",str(Path(EFI).resolve()),"-net","none","-display","none",
                "-serial","file:null","-monitor","none","-device","qemu-xhci","-device","usb-kbd"],
               cwd=root,check=True,stdin=subprocess.DEVNULL)
dt.write_bytes(fixed(root/"board.dtb","55547c4d8e83443abceca80fbc8214467fc43cb7e9bd6a523988ad6587e9f970"))
def put(node,key,kind,*values):
    subprocess.run(["fdtput","-p","-t",kind,dt,node,key,*values],check=True)

put("/","model","s","Qualcomm Technologies, Inc. Muyu based on SM8635")
put("/","compatible","s","qcom,cliffs-mtp","qcom,cliffs","qcom,mtp")
put("/","qcom,msm-id","x","282","10000","278","10000","283","10000","266","10000")
put("/","qcom,board-id","x","8","0")
put("/memory@40000000","reg","x","0","40000000","0","c0000000","0","81234000","0","0")
put("/reserved-memory","#address-cells","x","2")
put("/reserved-memory","#size-cells","x","2")
put("/reserved-memory","ranges","x")
put("/reserved-memory/splash_region","reg","x","0","e3940000","0","2b00000")
put("/reserved-memory/splash_region","label","s","cont_splash_region")
put("/reserved-memory/ramoops_region","reg","x","0","a7000000","0","400000")
put("/reserved-memory/ramoops_region","compatible","s","ramoops")
put("/reserved-memory/ramoops_region","record-size","x","40000")
put("/soc/psci","method","s","smc")
put("/soc/psci","compatible","s","arm,psci-1.0")
put("/pcie@10000000","status","s","disabled")
put("/chosen","bootargs","s","bootconfig init=/init lab.pad=".ljust(1436,"z"))
put("/chosen","linux,initrd-start","x","0","b6ab1000")
put("/chosen","linux,initrd-end","x","0","b7ffe844")
mixed36.profile(dt,"full32")
put("/soc/ufshc@1d84000","phys","x","71")
put("/soc/ufsphy_mem@1d80000","phandle","x","71")
buf=bytearray(dt.read_bytes().ljust(0xef5cb,b"\0"))
require(len(buf)==0xef5cb,"size")
struct.pack_into(">I",buf,4,len(buf))
dt.write_bytes(buf)
print("B",sha256(orig).hexdigest(),"tree",sha256(buf).hexdigest())
source=fixed("reserved_panel.c","cdaa5829949c21a552cbdca217cf0f5667cb4c4092c63eacd4bbf106cfb4e0f7").decode()
panel=fixed("virtual_panel.c","79f10991416bb24b8b5dd7d17343cb81acc9a11795fd1f973b871fb4a9f6a349").decode()
source=source.replace("0xc6000000ULL","0xb6000000ULL").replace('"virtual_panel.c"','"panel37.c"')
panel=panel.replace("EVENT_OFFSET / 4096 + 1","0x2b00")
(root/"reserve37.c").write_text(source)
(root/"panel37.c").write_text(panel)
(root/"UniXNU.efi").write_bytes(fixed("UniXNU.efi","ce86afd1290458d84d4a58e6133b7c1f54f9bd1118a5212763d000e4c3575578"))
inc="/project/Mu_Basecore/MdePkg/Include"
subprocess.run(["clang","--target=aarch64-windows-msvc","-Oz","-Wall","-Wextra","-Werror","-ffreestanding",
    "-fno-builtin","-fshort-wchar","-I"+inc,"-I"+inc+"/AArch64","-c","reserve37.c","-o","panel.obj"],cwd=root,check=True)
subprocess.run(["lld-link","/machine:arm64","/subsystem:efi_application","/entry:Panel","/timestamp:0",
    "/nodefaultlib","/out:panel.efi","panel.obj"],cwd=root,check=True)
print("panel",sha256((root/"panel.efi").read_bytes()).hexdigest())
