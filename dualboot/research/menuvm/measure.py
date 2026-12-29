# SPDX-License-Identifier: MIT
"""Offline verification of four signed metadata images and three source components.
Use only inside the isolated lab after full avb_slot_verify over this virtual disk.
"""
import ctypes as c
from hashlib import sha256
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parent
PINS = {
    "kernel_pin": "276924ebf7ce7594dadb2fea9bae554ec8ebd9447b67d091c99840c0da80ecd1",
    "vendor_pin": "bbe5348f436246934782a0c4c7d8b280572277b73bba4e5127cc7f32d3d30c4d",
    "generic_pin": "8573afb012d0728785d2ef8db32fe705a58e4cf5d4473473aed878c4e71c3341",
    "release_key": "bb9cd3d38a9e74efed387ef068eeb8f6d2c23f5221fe0d53bdc697e44dcedf62",
}
# Partitions in libavb order, not physical order. Offsets refer solely to
# the already verified factory release, never the current patched init_boot.
PARTS = [
    ("vbmeta_a",0,6912,"01330fcd733efc94e62c8f235c2ad43412cd0337356c5a0af0a726d831ca61fd"),
    ("boot_a",35823616,1728,"c7409f78220afb96805c48e9acbc4ecef283c828f8d2738290f183476eccd7df"),
    ("recovery_a",27594752,1472,"78d58722b1e4c5e0375bc95578a179541fcc5e1979f08b9d3fb7fff1c520f3f9"),
    ("vbmeta_system_a",0,2816,"b4de1799ac26a7d932229afda0016e06fad2e993cd81be517f142614db843d48"),
]
SOURCES = ["avb_crypto","avb_util","avb_rsa","avb_vbmeta_image","sha/sha256_impl","sha/sha512_impl"]
FLAGS = ["-DAVB_COMPILATION","-I"+str(ROOT),"-I"+str(ROOT/"libavb"),"-I"+str(ROOT/"libavb/sha"),"-I."]
C = [ROOT/"libavb"/(n+".c") for n in SOURCES]+[ROOT/"measure.c",ROOT/"sysdeps.c"]


def valid(ok,reason):
    if not ok:
        raise ValueError(reason)


def pin(wd):
    def array(h):
        return "{"+",".join(map(str,bytes.fromhex(h)))+"}"
    text="".join("static const uint8_t "+k+"[32]="+array(v)+";\n" for k,v in PINS.items())
    text+="static const uint8_t meta_pin[4][32]={"+",".join(array(p[-1]) for p in PARTS)+"};\n"
    (wd/"measure_pins.h").write_text(text)
    source=(ROOT/"libavb.sha256").read_bytes()
    valid(sha256(source).hexdigest()=="aa165edceae8908657a4b190e9ca902cefb38aa89448f98aac584e4e7bf505e5","library list")
    for row in source.decode().splitlines():
        digest,name=row.split()
        p=ROOT/name
        valid(p.resolve()==p and sha256(p.read_bytes()).hexdigest()==digest,name)


def package(raw,wd,payload,avb):
    from volumes import layout
    pin(wd)
    valid(raw==wd/"guest.raw" and raw.resolve()==raw and raw.is_file() and
          wd.parent==ROOT/"bundle-m43.virtual/verified","disk")
    rows={row[0]:row[1] for row in layout(True)[0]}
    frames=b""
    with raw.open("rb") as f:
        for name,offset,size,digest in PARTS:
            f.seek(4096*rows[name]+offset)
            block=f.read(size)
            valid(len(block)==size and sha256(block).hexdigest()==digest,name)
            frames+=block
    values=b"\n".join(avb[3:6])+b"\n"
    cfg=payload[-799:-20]
    valid(len(values)==156 and len(cfg)==779 and cfg.index(values)==590 and
          cfg[746:]==avb[6]+b"\n" and len(frames)==12928,
          "unexpected official command line layout")
    result=payload[:359022]+cfg[:590]+cfg[746:]+frames
    valid(all(x not in result for x in avb[3:6]),"measurement present in source")
    return result


def compiler(wd,common):
    # Clang's freestanding inttypes.h expects target C library headers.
    # This subset uses only the standard integer types.
    (wd/"inttypes.h").write_text("#include <stdint.h>\n")
    subprocess.run(common+["-std=c11",*FLAGS,*C],cwd=wd,check=True,timeout=40)
    return [p.stem+".o" for p in C]


def test(wd,pack,payload,rd):
    subprocess.run(["/usr/bin/gcc","-O2","-fno-builtin","-std=c11","-Werror","-Wall","-Wextra",
                    "-shared","-fPIC","-Wl,-z,defs",*FLAGS,*C,"-o","compare.so"],
                   cwd=wd,check=True,timeout=30)
    lib=c.CDLL(str(wd/"compare.so"))
    lib.measure44.argtypes=[c.c_void_p,c.c_size_t]*4
    lib.measure44.restype=c.c_int
    lib.reset44.argtypes=[]
    lib.reset44.restype=None
    k=c.create_string_buffer((wd/"kernel").read_bytes())
    r=c.create_string_buffer(rd)
    m=c.create_string_buffer(pack[-12928:])
    expected=payload[-209:-53]
    valid(len(expected)==156 and expected.startswith(b"androidboot.vbmeta.hash_alg="),"offset")
    def once(expect,nk=35817984,nr=22337604,nm=12928):
        buf=c.create_string_buffer(b"?"*156)
        code=lib.measure44(k,nk,r,nr,m,nm,buf,156)
        lib.reset44()
        valid(code==expect and buf.raw[:156]==(expected if not code else bytes(156)),(code,expect))
    once(0)
    for args in [(35817983,), (35817984,22337603), (35817984,22337604,12927)]:
        once(2,*args)
    for part,pos,err in [(k,128,40),(r,0,41),(r,20026575,42),(r,22334345,43)]:
        old=part[pos]
        part[pos]=bytes([old[0]^1])
        once(err)
        part[pos]=old
    off=0
    for i,(_,_,size,_) in enumerate(PARTS):
        old=m[off]
        m[off]=b"?"
        once(10+i)
        m[off]=old
        off+=size
    once(0)
    print("PASS two matches against full avb_slot_verify; eleven bad inputs refused with empty output")
