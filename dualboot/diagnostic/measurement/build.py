# SPDX-License-Identifier: MIT
"""Generate the diagnostic on a fresh, private copy of the measured RAM/43 lab."""
import hashlib
from pathlib import Path
import re
import sys

def require(ok,why):
    if not ok:
        raise ValueError(why)

def fixed(p,digest):
    f=Path(p)
    require(f.resolve()==Path.cwd()/p and f.is_file(),p)
    data=f.read_bytes()
    require(hashlib.sha256(data).hexdigest()==digest,p)
    return data

def sub(data,a,b):
    require(data.count(a)==1,a)
    return data.replace(a,b)

def emit(name,data):
    with open(name,'x') as f:
        f.write(data)
    print(name,hashlib.sha256(data.encode()).hexdigest())

require(Path('/.dockerenv').is_file() and
        re.fullmatch(r'/tmp/m15-placement\.[A-Za-z0-9]+/bundle-m44\.[A-Za-z0-9]+',str(Path.cwd())),
        'private build only')
for name,pin in [
    ('measure.c','8eeabe00b73642615fbc04b3011389f32b6260c079ef3fb04eaf4122a8c53354'),
    ('measure.py','0080df64cd25ef3c0a6bca472f565c1fe4249d70576cddf9558f2bf4b36b0df2'),
    ('sysdeps.c','6a8680d0d19e5a93b327062ba54b204c1e9741bd25aaf2de7963ffed23f6dcc4')]:
    fixed('src/'+name,pin)
blob=fixed('src/signed.bin','a0f295b7deb5189fd12e6257eef3552d7b8751c4dc3afb41b1615465348ab9b3')
require(len(blob)==12928,'stock metadata')
target=fixed('lab/target43.c','41105ba6a2967195aca3e50e87b2fdc9f92034b5b5e1415701d92574befcfe2b').decode()
boundary='    // Replace BOTH vendor and generic archives, including their padding.'
require(target.count(boundary)==1,'PID1 boundary')
target=sub(target,'#include "base37.inc"','#include "base37.inc"\n#include "chain44.inc"')
emit('lab/chain44.inc','static const _Alignas(16) uint8_t signed44[]={'+','.join(map(str,blob))+'};\n')
emit('lab/check44.c',target.split(boundary)[0]+Path('src/diagnostic.inc').read_text())
fixed('lab/launch43.h','6749e4cecb2c350c2fe7c09211b3304c6324ea134e8ae3f2ac8bc2549f82d971')
build=fixed('lab/build43.py','0ef22913a368b1c67e505e4ce44879792f4d96e2d728110925cfb75ebe77d48b').decode()
build=sub(build,'bundle-m43.','bundle-m44.')
build=build.replace('target43.c','check44.c').replace('target43.o','check44.o')
build=sub(build,'    with TemporaryDirectory() as tmp:',"""    sys.path.insert(0,str(Path('../src').resolve()))
    from measure import compiler,pin
    with TemporaryDirectory() as tmp:""")
build=sub(build,'        crc=[','''        pin(wd)
        avb=compiler(wd,common+lib)
        crc=[''')
build=sub(build,'*objs,"check44.o"','*objs,*avb,"check44.o"')
build=sub(build,'    save("app43-', '''    require(data.count(Path('../src/signed.bin').read_bytes())==1,"metadata")
    for forbidden in (b'muyu.virtual=',b'androidboot.fixture',b'androidboot.vbmeta.digest=a0f295',
                      b'androidboot.vbmeta.size=12928'):
        require(forbidden not in data,"fixture or constant")
    save("app43-''')
emit('lab/build44.py',build)
