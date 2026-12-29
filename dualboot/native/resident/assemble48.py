# SPDX-License-Identifier: MIT
"""MUYU / 48, a single compressed Linux, no GKI or Android chainloader."""
from pathlib import Path
from hashlib import sha256
import struct, subprocess, tempfile, zlib
from compress48 import kernel
from pack_m21 import EMPTY
from pack import require

def fixed(name,pin):
    p=Path(name)
    data=p.read_bytes()
    require(not p.is_symlink() and sha256(data).hexdigest()==pin,name)
    return data

def emit(path,data):
    with Path(path).open('xb') as f:
        f.write(data)
    print(path,len(data),sha256(data).hexdigest())

require(Path('/.dockerenv').exists() and Path.cwd().parent.name.startswith("menu48."),"isolated only")
source=fixed("app45.c","1637acf7cf730dfcc17fe734c55e8300f97b5f1f3acd2b27dd7881565ab98dd7").decode()
option="""#include <Protocol/LoadedImage.h>
static int route(EFI_BOOT_SERVICES *bs, EFI_HANDLE self)
{
    EFI_LOADED_IMAGE_PROTOCOL *image=NULL;
    EFI_GUID guid=EFI_LOADED_IMAGE_PROTOCOL_GUID;
    static const CHAR16 option[]=L"muyu.nativeA48";
    if (bs->HandleProtocol(self,&guid,(VOID **)&image)!=EFI_SUCCESS || !image) return -1;
    if (!image->LoadOptionsSize && !image->LoadOptions) return 0;
    if (!image->LoadOptions || image->LoadOptionsSize!=sizeof(option)) return -1;
    for (UINTN i=0;i<sizeof(option)/sizeof(option[0]);i++)
        if (((const CHAR16 *)image->LoadOptions)[i]!=option[i]) return -1;
    return 1;
}"""
payload="""    UINT64 *request=(UINT64 *)(image+0x1d59880U);
    if (request[0]!=0x473459554d55594dULL || request[1] || request[2]) goto done;
    if (choice==1) {
        request[1]=0x4134374543494f48ULL;
        request[2]=~request[1];
    }
"""
source=source.replace("63443456U","61215232U").replace('#include "launch45.h"',option)
source=source.replace("route37(","route(").replace("    if (choice==1) return hyperos45(parent,bs,decoder);\n","")
source=source.replace("    status = bs->LoadImage",payload+"    status = bs->LoadImage")
require(source.count('request[2]=')==1
        and 'hyperos45' not in source and source.count('LoadImage(')==1,'route')
emit("app48.c",source.encode())
inc=Path("/project/Mu_Basecore/MdePkg/Include")
common=["clang","--target=aarch64-windows-msvc","-Oz","-Wall","-Wextra","-Werror","-ffreestanding",
        "-fno-builtin","-fno-stack-protector","-ffunction-sections","-fdata-sections","-c",
        "-I"+str(inc),"-I"+str(inc/"AArch64")]
def build(name,assembly,entry,flags,data,incbin):
    with tempfile.TemporaryDirectory() as d:
        p=Path(d)
        (p/incbin).write_bytes(data)
        (p/"input.c").write_bytes(assembly)
        subprocess.run(common+flags+["input.c","-o","file.obj"],cwd=p,check=True)
        subprocess.run(["lld-link","/machine:arm64","/subsystem:efi_application","/entry:"+entry,
             "/timestamp:0","/nodefaultlib","/out:app.efi","file.obj"],cwd=p,check=True)
        app=(p/"app.efi").read_bytes()
        require(app.count(data)==1,"incbin")
        emit(name,app)
        return app

for label,level,pin in [
    ("tablet","board","a8c8c1b014c472aa25e4ef17e5ad18cf23dab133a8c462521aa4dce0c6295402"),
    ("machine","el2","c7a69e8f931020ab1ac805b226e26a34f1ab4b56adb4671f9387a46e57a431a7")]:
    z=fixed("linux-"+level+".z",pin)
    raw=kernel(level)
    require(raw.index(EMPTY)==0x1d58040 and raw[0x1d59880:0x1d59898]==struct.pack("<QQQ",0x473459554d55594d,0,0),"records")
    crc=[f"-DPACK_SIZE={len(z)}U",f"-DPACK_CRC={zlib.crc32(z)}U",f"-DRAW_CRC={zlib.crc32(raw)}U"]
    app=build("app48-"+label+".efi",source.encode(),"Launch",crc,z,"linux.z")
    require(app.count(EMPTY)==1 and app.index(EMPTY)%8==0 and
            app.count("muyu.nativeA48\0".encode("utf-16-le"))==1,"payload")
    print(label, "offset", hex(app.index(EMPTY)))
fixed("model43/panel37.c","2b79c92b34ba58883e6910b1fab53aee80e4a17d0fc94759f3624b1671171e13")
fixed("model43/reserve37.c","64c1700a72c5a83f8cc3f5ccb82f7dea4c7ab6b07f8eb74fc3d9742f108bd6a3")
fixed("UniXNU.efi","a98d0bd59c80304f7994f639cd395227ee9037e08a15ab93e6d1844e9db0834a")
subprocess.run(common+["model43/reserve37.c","-o","panel48.obj"],check=True)
subprocess.run(["lld-link","/machine:arm64","/subsystem:efi_application","/entry:Panel","/timestamp:0",
                "/nodefaultlib","/out:model43/guarded48.efi","panel48.obj"],check=True)
fixed("model43/guarded48.efi","170a3b0e10552b40f249776b23c6cc55e79c36d1ce11cbfb62ef4186a7afc508")
