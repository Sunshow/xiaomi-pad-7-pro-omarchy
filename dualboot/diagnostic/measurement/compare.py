# SPDX-License-Identifier: MIT
"""Compare the entire non-VM diagnostic copy against Python's reconstruction.

Use in the sealed local lab with a synthetic board tree and synthetic bootconfig.
Pass the path to the known stock GKI. No hardware or network required.
"""
from hashlib import sha256
from pathlib import Path
import sys

lab=Path.cwd()
if not (Path('/.dockerenv').is_file() and lab.name=='lab' and lab.parent.name.startswith('bundle-m44.')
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
sub('bundle-m43.','bundle-m44.')
sub('target43.c','check44.c')
sub('41105ba6a2967195aca3e50e87b2fdc9f92034b5b5e1415701d92574befcfe2b',
    '29b23a0c350845e1ad8faaa524d7380b377a4f2e640fb257c3dc0106bef3d331')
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
archive=init.ljust(22336562,b'\0')+cfg+struct.pack('<II',len(cfg),sum(cfg))+b'#BOOTCONFIG\n'
require(len(archive)==len(rd),"length")
def run(root):
    pin(root)
    k=ct.create_string_buffer(gki)''')
sub('    fixed(c,"348599294c134d2b55a6fba5fcac9c01630242cc519570a764557cf33c668788")',
    '    print("host comparison C",sha256(c.read_bytes()).hexdigest())')
sub('"-o",lib,c,','"-fno-builtin","-I"+str(root),*FLAGS,*C,"-o",lib,c,')
sub('[ct.c_void_p]*4','[ct.c_void_p]*5')
sub('"damaged":2','"damaged":2,"changed_gki":14')
sub('        result=prep(a,buf,b,dst)', '''        if case=="changed_gki":
            k[0]=bytes([gki[0]^1])
        original=sha256(k.raw).digest()
        result=prep(a,buf,b,dst,k)
        require(sha256(k.raw).digest()==original,"kernel modified")''')
sub('out[:22336719]==init.ljust(22336719,b"\\0") and','out==archive and')
# Only evaluate the pinned suite, with the above substitutions.
exec(compile(suite,"copy44.py","exec"),{"__name__":"__main__"})
