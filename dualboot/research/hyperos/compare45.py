# SPDX-License-Identifier: MIT
"""Compare the entire tablet profile copy against Python's reconstruction.

Use in the sealed local lab with a synthetic board tree and synthetic bootconfig.
Pass the path to the known stock GKI. No hardware or network required.
"""
from hashlib import sha256
from pathlib import Path
import sys

lab=Path.cwd()
if not (Path('/.dockerenv').is_file() and lab.name=='lab' and lab.parent.name.startswith('bundle-m45.')
        and Path('/tmp') in lab.parents and len(sys.argv)==2):
    raise SystemExit("isolated diagnostic model required")
old=Path("pair43.py").read_bytes()
if sha256(old).hexdigest()!="00f12dbcaaa9bf9d9ecc3843e7039caeaf79f17ebb8808ce124f5957f13fac89":
    raise ValueError("baseline suite")
suite=old.decode()
def sub(a,b):
    global suite
    if suite.count(a)!=1:
        raise ValueError(a)
    suite=suite.replace(a,b)
sub('bundle-m43.','bundle-m45.')
sub('target43.c','check45.c')
sub('41105ba6a2967195aca3e50e87b2fdc9f92034b5b5e1415701d92574befcfe2b',
    '81243da4770dc30583975e5e544c0a728609a6fc76698f8e50575d4245ddb360')
sub('9d80b60445106b28613e4368a917e93a980e6a36e5d16f12098d324a2cee583c',
    'c22ff8e85c3fbefe5461a1507aea032697bb7c87406137d12993248fa114adfa')
sub('def run(root):',r'''sys.path.insert(0,str(Path('../src').resolve()))
from measure import FLAGS, C, pin
meta=fixed('../src/signed.bin','a0f295b7deb5189fd12e6257eef3552d7b8751c4dc3afb41b1615465348ab9b3')
fixed('chain44.inc','e1d4100691cd91322c0ffd685b405a4e7ece9d69250e2fe1a093f384ad556087')
gki=fixed(sys.argv[1],'276924ebf7ce7594dadb2fea9bae554ec8ebd9447b67d091c99840c0da80ecd1')
needle='(const uint8_t *)(uintptr_t)0xb2000000'
require(code.count(needle)==1 and code.count("unsigned char *dst)")==1,"test seam")
code=code.replace(needle,"test_kernel").replace("unsigned char *dst)","unsigned char *dst,const uint8_t *test_kernel)")
cfg=rd[-885:-21].replace(b'androidboot.slot_suffix=_b',b'androidboot.slot_suffix=_a')+b'\n'
cfg+=b"androidboot.vbmeta.hash_alg=sha256\nandroidboot.vbmeta.size="+str(len(meta)).encode()
cfg+=b"\nandroidboot.vbmeta.digest="+sha256(meta).hexdigest().encode()+b"\n\0"
require(len(cfg)==1022 and cfg.count(b'androidboot.')==32,"key count")
archive=rd[:-1042]+cfg+struct.pack('<II',len(cfg),sum(cfg))+b'#BOOTCONFIG\n'
require(len(archive)==len(rd) and sha256(archive).hexdigest()==
        "48e30320681eb7179a1e8d4e2f6288906aebe611957bde48f06a019ae44948f1","full copy")
def run(root):
    pin(root)
    k=ct.create_string_buffer(gki)''')
sub('    fixed(c,"348599294c134d2b55a6fba5fcac9c01630242cc519570a764557cf33c668788")',
    '    print("host comparison C",sha256(c.read_bytes()).hexdigest())')
sub('"-o",lib,c,','"-fno-builtin","-I"+str(root),*FLAGS,*C,"-o",lib,c,')
sub('[ct.c_void_p]*4','[ct.c_void_p]*5')
sub('"damaged":2','"damaged":2,"vendor":14,"generic":14,"padding":2,"unsafe":2,"changed_gki":14')
sub('e855e1e50b47c0177fc4d4552c242d62b3098003839f441227e811c215ba4f5d',
    '8280494b184e563ad087b049aef6b9ad4d7be596f51705a0bedb91deb8f21c7c')
sub('from disk43','from disk45')
sub('.prepare43','.prepare45')
sub('        raw=bytearray(','''        if case=="unsafe":
            put("/chosen","bootargs","s","bootconfig init=/init root=/test".ljust(1436,"z"))
        raw=bytearray(''')
sub('        a=ct.create_string_buffer', '''        if case in ("vendor","generic","padding"):
            idx=dict(vendor=1,generic=20026575,padding=22334345)[case]
            data=data[:idx]+bytes([data[idx]^1])+data[idx+1:]
        a=ct.create_string_buffer''')
sub('        result=prep(a,buf,b,dst)', '''        if case=="changed_gki":
            k[0]=bytes([gki[0]^1])
        original=sha256(k.raw).digest()
        result=prep(a,buf,b,dst,k)
        require(sha256(k.raw).digest()==original,"kernel modified")''')
sub('out[:22336719]==init.ljust(22336719,b"\\0") and','out==archive and')
sub(suite[suite.index('init=fixed("storage.lz4"'):suite.index('sys.path.insert(0,str(Path(\'../src')],"")
sub(suite[suite.index('    c.write_text('):suite.index('    print("host comparison C"')],'    c.write_text(code)\n')
sub(suite[suite.index('            require(get("/chosen"'):suite.index('            for path in ("ufshc')],'''            require(get("/chosen","bootargs")=="bootconfig init=/init lab.pad=".ljust(1436,"z"),"params")
            require(get("/chosen","linux,initrd-start","x")=="0 b8000000" and
                    get("/chosen","linux,initrd-end","x")=="0 b954d844","addresses")
''')
sub(suite[suite.index('            require(get("/pmem'):suite.index('            print("target"')],'''            nodes=subprocess.check_output(["fdtget","-l",sealed,"/"]).decode().splitlines()
            keys=subprocess.check_output(["fdtget","-p",sealed,"/reserved-memory/splash_region"]).decode().splitlines()
            require("pmem@e4200000" not in nodes and "no-map" not in keys and
                    get("/reserved-memory/original@b6000000","no-map","x")=="" and
                    get("/reserved-memory/original@b6000000","reg","x")=="0 b6000000 0 2000000","guard")
''')
# Only evaluate the pinned suite, with the above substitutions.
exec(compile(suite,"copy45.py","exec"),{"__name__":"__main__"})
