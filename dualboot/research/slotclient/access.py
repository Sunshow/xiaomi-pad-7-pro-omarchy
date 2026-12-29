# SPDX-License-Identifier: MIT
"""Assemble the normal (non-debug) SELinux policy files for a local comparison.
Only accepts the pinned, disposable lab's copies. No device or kernel interface.
"""
from ctypes import CDLL, c_void_p, c_char_p, c_int
from hashlib import sha256
from pathlib import Path
import os
import sys
from tempfile import TemporaryDirectory

ROOT=Path(__file__).resolve().parent


def check(cond,msg):
    if not cond:
        raise ValueError(msg)


def sources():
    check(ROOT==Path.cwd() and ROOT.name=="client" and Path("/.dockerenv").is_file(),"isolated client lab")
    check(sha256((ROOT/"pick.py").read_bytes()).hexdigest()=="c4806eeb44c7c6ce8eef3d07a63fa2d54f8c385c6a74f55903b6c9c39fe55da7","tools")
    sys.path.insert(0,str(ROOT))
    import pick as p
    p.isolated()
    p.dump=p.pin(p.STOCK/'dump.erofs','d18484b7fa091df47b999e4ab0ba50169e4696f3bec3566c3621e80cb0e3f540')
    decoder=p.pin('/usr/lib/aarch64-linux-gnu/liblz4.so.1','d1482a2f74152881d8b83708fedae7bca039f5608024f1178dc21a17df9887a7')
    p.lz=CDLL(str(decoder)).LZ4_decompress_safe
    p.lz.argtypes=(c_char_p,c_void_p,c_int,c_int)
    p.lz.restype=c_int
    os.chdir(p.STOCK)
    sys.path.insert(0,str(p.STOCK))
    from files import manifest, get, decode
    from policy import STEPS
    table=manifest(Path("coverage.json").read_bytes())
    pages=get(table)
    for kind in ("policy","compiled"):
        plan,pin=STEPS[kind]
        additions=decode(table,p.pin(plan.__name__+".bin",pin).read_bytes(),plan)
        check(all(pages.get(at,data)==data for at,data in additions.items()),"inconsistent pages")
        pages.update(additions)
    system=p.pin("signed-system.bin","2178b91fbae3d33ce0dce943ba710c95795d75b460fe674b78fe4af5bb711486")
    vendor=p.pin("vendor.signed","fd9640f1eb9c051405b9382c06b5d44cb00c3884db723ceeada748c21723d1a6")
    ext=p.pin("system_ext.signed","33ad819baa0108408b9b2b5fad9b2f021890f9716281ab13d507cb771efce74a")
    check(p.unpack(vendor,"/etc/selinux/plat_sepolicy_vers.txt")==b"34.0\n","vendor policy version")
    with TemporaryDirectory(dir=ROOT) as tmp:
        locations={"system":system,"vendor":vendor,"system_ext":ext}
        for k in ("product","odm"):
            fs=Path(tmp)/k
            e=table[k]
            with fs.open('xb') as f:
                f.truncate(e['length'])
                local=0
                for base,size in e["extents"]:
                    for at,block in pages.items():
                        if base<=at<base+size and local+at-base<e["length"]:
                            f.seek(local+at-base)
                            f.write(block)
                    local+=size
            locations[k]=fs
        inputs={}
        for part,names in (
            ("system",("plat_sepolicy","mapping/34.0","mapping/34.0.compat")),
            ("system_ext",("system_ext_sepolicy","mapping/34.0","mapping/34.0.compat")),
            ("product",("product_sepolicy","mapping/34.0")),
            ("vendor",("plat_pub_versioned","vendor_sepolicy")),
            ("odm",("odm_sepolicy",)),
        ):
            for name in names:
                path=("/system" if part=="system" else "")+"/etc/selinux/"+name+".cil"
                fs=locations[part]
                if name.endswith("compat"):
                    details=p.tool(p.dump,['-e','--path='+path,fs])
                    if "Size: 0 " in details:
                        print(part,name,"empty")
                        continue
                data=p.unpack(fs,path)
                check(len(data)>0 and b"\0" not in data and data.isascii(),path)
                key=part+"/"+name
                inputs[key]=data
                print(key,len(data),sha256(data).hexdigest())
    os.chdir(ROOT)
    print("CIL",len(inputs),sum(map(len,inputs.values())),sha256(b"".join(inputs.values())).hexdigest())
    return inputs


if __name__=="__main__":
    sources()
