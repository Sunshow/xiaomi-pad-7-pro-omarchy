# SPDX-License-Identifier: MIT
"""Produce a physical profile and a separate QEMU profile. No target I/O."""
from hashlib import sha256
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import zlib

if (not Path("/.dockerenv").is_file() or Path.cwd().name!="lab" or Path("/tmp") not in Path.cwd().parents
    or not Path.cwd().parent.name.startswith("bundle-m37.")):
    raise SystemExit("isolated lab only")
import sys
sys.path.insert(0,str(Path.cwd()))
from pack import require
from pack_m21 import EMPTY
from compress36 import kernel

def pinned(name,pin):
    p=Path(name)
    data=p.read_bytes()
    require(not p.is_symlink() and sha256(data).hexdigest()==pin,name)
    return data

def save(name,blob):
    with Path(name).open("xb") as f:f.write(blob)
    print(name,len(blob),sha256(blob).hexdigest(),flush=True)

def text(name,pin):
    return pinned(name,pin).decode()

def replace(src,old,new):
    require(src.count(old)==1,old)
    return src.replace(old,new)

for source,pin in {
    "layout32.inc":"a9706eedef80910751e1d7190ccfe4fc37c19da10816a4778c3330cc26195c87",
    "inspect32.c":"479eeeaf8e9d800e71133a8d41ba8d9d1605cfc91ccedcf7f86322f725be0ac9",
    "combined33.c":"2ab7c935f9a1b10f81ac52e799cff7daac8e8dadef032695e85b90eff7e16174",
    "profile33.h":"0ae42ec2f800ad3b0a9d6f5b07f826b60fd3bb00d57afd5e933fbcb5aa3f8a34",
    "values36.inc":"2f0d19e025074a4ee0de0af7a6ebc1a96e411cb3db17cc3e4e7ad58da678f363",
    "efi_view36.h":"0c3825ac67ddfc9f988bd75a8d569d9587f95f1a4461d16c613ce7c68c0f9a94",
    "dt-lib/compile.sh":"1cac2fab041a2b8c7f5f7ff7d3a1744b3e858e3a3b6c49352929c3d180dfab85",
    "dt-lib/runtime.c":"56c578764e932a81a2adc07442ddbf41fb7bd11685dcf79c1221325008ae2bd3",
    "dt-lib/detach.c":"3c56dd6ac4cad1a06c61f2170425e732b20dbef086739899a5dcf2b6f9802433",
    "dt-lib/retarget.c":"6e62fb1a5ef73b99d8e68ced619d325eda0fe3e66074afb28605380571a47f5a",
    "zero.c":"165da87567223086788ebf5a4c8c0b61f65e9a18c98c013cd13827f5404b7101"}.items():
    pinned(source,pin)
display=text("display36.c","ac6ddfc512bc04c0f1cb0215616820c28e7146723f42fbde4a4d01e8d2b7901d")
h=text("board36.h","4f30a76bd74322a4473b17f63407fcdb3e425d0039b074273c6030fe312a9f0c")
coverage=text("coverage35.h","dea4d9dfe897949bc4bbc673c10802a37fd6b661fa1a8fda241b5c5d4ceb5528")
helpers=(display[display.index('#include "combined33.c"'):display.index("// A private copy")] +
         h[h.index("struct fact36"):h.index("#define VIEW36_BYTES")] +
         h[h.index("static void identity36"):] +
         coverage[coverage.index("struct section35"):coverage.index("// This selects")])
placement=text("placement.h","0e4a3e427ae9d5ad5d1d0855acc22790f2478c0cdf37b71ffddc2e6960b6bfa8")
native=text("native.inc","142fa6edc93f0f0e47098300b076d8b829f417ca6cee9e7951932af427565517")
jump=native[native.index("extern __attribute__"):native.index("static EFI_STATUS finish")].replace("boot_virt","enter37")
loader=text("loader.c","65fbc20b43652f3f376fe760da94a1e9ff6adb9b4005455962c10695d7598b72")
loader=replace(loader,"0x1d59040U","0x1d58040U")
loader=replace(loader,"EFI_STATUS EFIAPI Launch",'#include "launch37.h"\nEFI_STATUS EFIAPI Launch')
point="    status = bs->AllocatePool(EfiLoaderData, size, (VOID **)&image);"
loader=replace(loader,point,'''    int choice=route37(bs,parent);
    if (choice<0) return EFI_INVALID_PARAMETER;
    if (choice==1) return diskless37(parent,bs,decoder);
'''+point)
rd=pinned("view37.lz4","7c2a57ca370f3c9883cab0446d11ae62b4fb638dd53a419306f7a1366632dc69")
gki=pinned("GKI.z","94fea6eba8152804c2ab93f7fbec44e0d81ea23198b8f1f95b679f0024f14130")
require(len(rd)==460519 and zlib.crc32(rd)==0x60dfcb75 and len(gki)==14774505,"payload")
base=Path("/project/Mu_Basecore/MdePkg")
f=base/"Library/BaseFdtLib/libfdt/libfdt"
pinned(f/"fdt_rw.c","dd7c00cd8c23638a934b20f902ac94dbd75c752455549f55b6a7baf30d51daea")
subprocess.run(["bash","compile.sh"],cwd="dt-lib",check=True)
objs=sorted(p.resolve() for p in Path("dt-lib").glob("*.o"))
common=["clang","--target=aarch64-windows-msvc","-Oz","-Wall","-Wextra","-Werror","-ffreestanding",
        "-fno-builtin","-fno-stack-protector","-ffunction-sections","-fdata-sections","-c"]
lib=["-I"+str(Path("dt-lib/minimal").resolve()),"-I"+str(f)]
inc=["-I"+str(base/"Include"),"-I"+str(base/"Include/AArch64")]
for name,code in (("base37.inc",helpers),("sample37.inc",placement[placement.index("#define VM31_BUF"):placement.index("static UINT64 trial31")]),
                  ("jump37.inc",jump),("app37.c",loader)):
    Path(name).write_text(code)
for label,level,pin in [
    ("tablet","board","34e93ebfac0d6f4bef4f4499eb2d8bdd59a054b9f3aec3847b1ddae15f9383bf"),
    ("machine","el2","d99d28a4518ddae1cb5fef173134b55db8fc956dbfdf4b49c9c3d4fa8060637f")]:
    z=pinned("linux-"+level+".z",pin)
    raw=kernel(level)
    require(raw.index(EMPTY)==0x1d58040,"report")
    flags=[] if label=="tablet" else ["-DLAB37=1"]
    with TemporaryDirectory() as tmp:
        wd=Path(tmp)
        for name in ("view37.lz4","GKI.z","target37.c","app37.c","zero.c"):
            (wd/name).symlink_to(Path(name).resolve())
        (wd/"linux.z").write_bytes(z)
        local=["-I"+str(Path.cwd())]
        subprocess.run(common+flags+lib+local+["target37.c","zero.c",str(f/"fdt_rw.c")],cwd=wd,check=True)
        crc=[f"-DPACK_SIZE={len(z)}U",f"-DPACK_CRC={zlib.crc32(z)}U",f"-DRAW_CRC={zlib.crc32(raw)}U"]
        subprocess.run(common+flags+inc+local+crc+["app37.c"],cwd=wd,check=True)
        subprocess.run(["lld-link","/machine:arm64","/subsystem:efi_application","/entry:Launch",
             "/timestamp:0","/nodefaultlib","/out:app.efi",*objs,"target37.o","zero.o","fdt_rw.o","app37.o"],cwd=wd,check=True)
        data=(wd/"app.efi").read_bytes()
    require(all(data.count(x)==1 for x in (EMPTY,gki,z,rd,"muyu.diskless37\0".encode("utf-16-le"))),"data")
    require(data.index(EMPTY)%8==0 and (b"ttyAMA0" in data)==(label=="machine"),"identity")
    save("app37-"+label+".efi",data)
    print(label,"report",hex(data.index(EMPTY)))
