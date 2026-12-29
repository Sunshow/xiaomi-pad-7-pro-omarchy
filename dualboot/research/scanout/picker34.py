# SPDX-License-Identifier: MIT
"""QEMU only. Check the original B, replace only the generic copy in RAM, test return."""
from hashlib import sha256
from pathlib import Path
import shutil
import subprocess
import sys
import zlib


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def pinned(name, expected):
    p=Path(name)
    require(p.is_file() and not p.is_symlink(), p)
    raw=p.read_bytes()
    require(sha256(raw).hexdigest()==expected, p)
    return raw


def check_inputs():
    require(Path("/.dockerenv").is_file() and Path.cwd().name.startswith("route") and
            Path.cwd().parent.name=="panel34" and Path.cwd().parent.parent.name.startswith("bundle-m34.")
            and Path("/tmp") in Path.cwd().parents, "disposable container lab required")
    for name,digest in (
        ("check","ef4d55c4835f7898333b9756ad84974487b4ac6751c72e45daf4dc12a5e93f6b"),
        ("virtual.py","19e3ef8a30db455cb9af3d1e11d0f314efa611990ca76fabb1f0fd398dfec5e0"),
        ("fixtures.py","0681fa057d2517451183955011c9c40f375aaaa297aa691c626e454eac65c8ee"),
        ("references.py","d7251cb513a68474dfc0a2d32d915a0132dee17b279d56b73fedbb9a0f35e8f5"),
        ("stage26/geometry.json","51e94b8f36cd499a6e4956735e1d717c8ea78688ca4a2eba09b110c6717db12e"),
        ("diskless.py","8953db37a4bd5b4290de7faefc992a11405c3f228645a763a2af3805c641d0c5"),
        ("vendor32.py","750fbf5fe8a59c1e46ab97084f5716d971166b3ff91c8901584e8b3662217e24"),
    ):
        pinned(name,digest)
    sys.path.insert(0,str(Path.cwd()))


def panel_dt(path, case):
    def put(*args):
        subprocess.run(["fdtput",*args],check=True)
    for leaf in ("screen@e3940000","busy@e5441000"):
        put("-r",path,"/reserved-memory/"+leaf)
    for leaf,base,size in (("splash_region","e3940000","2b00000"),("busy@e6440000","e6440000","19bc0000")):
        p="/reserved-memory/"+leaf
        put("-c",path,p)
        put("-tx",path,p,"reg","0",base,"0",size)
        put(path,p,"no-map")
    if case!="missing":
        p="/pmem@e4200000"
        put("-c",path,p)
        put("-tx",path,p,"reg","0","e4200000","0","800000")
        put("-ts",path,p,"compatible","pmem-region")
        put(path,p,"volatile")
    return path.read_bytes()


def payload():
    import diskless
    from virtual import once
    # Give the person watching the screen five seconds to read the result.
    pinned("strip.cc","66b152d85a564c3b49dbe98a482031dc252b979a68fd1b764ad2804410e26b0a")
    src=pinned("test.cc","b2c684d5196e7de3b03434fc6f9aa413134cb50a0d2b87f5ab254cad30a1b721").decode()
    src=once(src,"    reboot(RB_AUTOBOOT);","    sleep(5);\n    reboot(RB_AUTOBOOT);")
    with open("route.cc","x") as f:
        f.write(src)
    subprocess.run(["g++","-Os","-std=c++17","-Wall","-Wextra","-Werror","-static","-s",
                    "route.cc","-o","route-init"],check=True)
    init=Path("route-init").read_bytes()
    strip=pinned("strip.bin","06a1860d592cb6cb2430d7bddaa9bb11bdf30f5cb8fb4e7f3b87d06ab3ce1018")
    rows=[(p,0o40755,b"",0,0) for p in ("sys","dev","proc")]
    data=diskless.archive(rows+[("dev/console",0o20600,b"",5,1),("strip",0o100400,strip,0,0),
                                ("init",0o100755,init,0,0)])
    require(0<len(data)<2307770,"generic size")
    print("display PID",sha256(init).hexdigest(),"archive",len(data),sha256(data).hexdigest())
    return data


# The #M32 source contains the inert earlier lab /init only, never Android init.
# Keep the source intact, and only replace the generic archive in the target.
COPY = r'''    if (end_view34 - view34 != VIEW34_N ||
        !mc_separate((UINTN)dst,VM_N,(UINTN)view34,VIEW34_N)) return EFI_COMPROMISED_DATA;
    bs->CopyMem(dst, original, VM_FIRST);
    bs->SetMem(dst+VM_FIRST,VM_BODY-VM_FIRST,0);
    bs->CopyMem(dst+VM_FIRST,view34,VIEW34_N);
    if (!mc_equal(dst,original,VM_FIRST) || !mc_equal(dst+VM_FIRST,view34,VIEW34_N))
        return EFI_COMPROMISED_DATA;
    for (UINTN i=VM_FIRST+VIEW34_N;i<VM_BODY;++i)
        if (dst[i]) return EFI_COMPROMISED_DATA;
    if (!fixture_matches() ||
'''

OBSERVE = '''            after = snapshot(FB,3200*2136*4)
            strip = Path("../../../strip.bin").read_bytes()
            expected = bytearray(previous)
            if SHOW:
                off = 3200*768*4
                expected[off:off+len(strip)] = strip
            require(after==expected,"whole screen")
            require(snapshot(FB+0x1b00000,4)==bytes.fromhex("37535845"),"EFI handoff")
            Image.frombytes("RGB",(3200,2136),after,"raw","BGRX").resize(
                (1200,801),Image.Resampling.LANCZOS).save(out/"report.png")
            print("PASS QMP compared all pixels, strip visible",SHOW)
'''


def prepare(case, archive):
    from virtual import once, replace_region, link
    from vendor32 import numbers
    src=Path("menu/prefilled/dual")
    wd=Path("menu")/case/"dual"
    code=pinned(src/"synthetic.c","251c293120e3ef0b580c17a4766bdacd0925fc45ae0ff99fa2778fd140c5904a").decode()
    script=pinned(src/"run.py","7da436d3aa59cbd413651c88e56cdab86982b6e55bc1b405eab73385367cef85").decode()
    old=pinned(src/"virt.dtb","496329e75edbe398caa6e3026a5a1bb16274fb579dd7998bb5b5c9657a217f70")
    pinned(src/"record.h","edc0b0b8940ac1c98c6dd2c86550585261a48838e38590fefed9e70eab4dcd49")
    pinned(src/"prepare.py","04dc86a23ae5579319956cdc89cf6eea3f250aeba016d7aaeb1c39c0b9b60b1b")
    original=pinned(src/"initrd","8d046f9c15220671790de185b1d0b96cc88046c4efc64473d4e3bd5412aaa588")
    shutil.copytree(src,wd,ignore=shutil.ignore_patterns("result","synthetic.obj","synthetic.efi"))
    target=bytearray(original)
    target[20026575:-885]=archive.ljust(2307770+2374,b"\0")
    offset=original.index(b"slot_suffix=_b\n",len(original)-885)+len(b"slot_suffix=_")
    target[offset]=ord("a")
    target[-16:-12]=sum(target[-885:-20]).to_bytes(4,"little")
    require(len(target)==len(original) and zlib.crc32(original)==455544945,"source")
    (wd/"generic").write_bytes(archive)
    tree=panel_dt(wd/"virt.dtb",case)
    handoff=subprocess.run(["./check"],input=tree,check=True,capture_output=True).stdout
    require(len(handoff)==len(tree)+68,"guard")
    code=once(code,numbers(old),numbers(tree))
    code=once(code,"1267937964U",str(zlib.crc32(target))+"U")
    code=once(code,"handoff, 10532, &crc)) || crc != 466286871U",
              f"handoff, {len(handoff)}, &crc)) || crc != {zlib.crc32(handoff)}U")
    code=once(code,"#define CASE_ID 0",r'''#define CASE_ID 0
#define VIEW34_N SIZE34U
__asm__(".section .rdata,\"dr\"\n.balign 16\nview34:\n.incbin \"generic\"\nend_view34:\n.text");
extern UINT8 view34[], end_view34[];
_Static_assert(VIEW34_N<2307770, "capacity");'''.replace("SIZE34",str(len(archive))))
    code=replace_region(code,"    bs->CopyMem(dst, original, VM_BODY);","        !mc_equal(original + VM_BODY",COPY)
    code=once(code,"22336719 prefix bytes equal","20026575 vendor bytes equal")
    (wd/"synthetic.c").write_text(code)
    link(wd)
    app=(wd/"synthetic.efi").read_bytes()
    require(app.count(archive)==1 and len(app)<800000 and original[:4096] not in app,"app payload")
    script=once(script,"ad9817a76634bcad0fc60ec7e85f60207215dcec4b65325adb349df86c209cab",sha256(app).hexdigest())
    script=once(script,"            target = original[:]",'''            target = original[:]
            target[20026575:-885]=Path("generic").read_bytes().ljust(2307770+2374,bytes(1))''')
    script=once(script,"            keycode = ",'''            previous=snapshot(FB,3200*2136*4)
            keycode = ''')
    script=once(script,'            wait("MUYU-LAB cfgA=", 18)',
                '            wait("MUYU VIEW rc='+("0" if case=="ok" else "5")+' reset=auto", 18)')
    script=replace_region(script,'            require(f"MUYU-LAB cfgA=', '            require(data.count(b"vm: 22336719',"")
    script=once(script,"22336719 prefix bytes equal","20026575 vendor bytes equal")
    script=once(script,'            require(snapshot(0xb6000000,len(whole)) == whole, "32 MiB after PID 1")',
                OBSERVE.replace("SHOW",str(case=="ok"))+
                '            require(snapshot(0xb6000000,len(whole)) == whole, "32 MiB after PID 1")')
    script=once(script,"(FB,FB+0x1b01000)","(FB,FB+0x2b00000)")
    script=once(script,'            command("system_reset")','''            wait("Restarting system",12)
            print("PASS PID 1 requested reboot")''')
    require("system_reset" not in script,"unexpected host reset")
    (wd/"run.py").write_text(script)
    print(case,"EFI",len(app),sha256(app).hexdigest())
    return wd


if __name__=="__main__":
    check_inputs()
    cases=sys.argv[1:] or ["ok","missing"]
    require(set(cases)<={"ok","missing"} and len(set(cases))==len(cases),"case")
    generic=payload()
    for case in cases:
        subprocess.run([sys.executable,"-Bu","run.py","android","result"],
                       cwd=prepare(case,generic),check=True,timeout=155)
