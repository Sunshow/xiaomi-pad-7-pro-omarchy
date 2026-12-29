# SPDX-License-Identifier: MIT
"""Exercise factory init's transition to SELinux setup, in QEMU only."""
from pathlib import Path
from tempfile import TemporaryDirectory
import sys,os
from hashlib import sha256

sys.path.insert(0,str(Path(__file__).resolve().parent))
from disk import ROOT, disk, manifest, run_avb, check
from start import add
from second import populate
from files import get
from rules import rules
from blocks import decode
from guest import boot

def install(raw,base,pages):
    with raw.open('r+b') as f:
        for off,b in sorted(pages.items()):
            f.seek(base+off)
            old=f.read(len(b))
            check(old==b or not any(old),'inconsistent mapped range')
            f.seek(base+off)
            f.write(b)

from support import support
from apex import apex
from drivers import drivers
from tools_pages import tools_pages
from extra_rc import extra_rc

# Cumulative workloads. Each step also requires all the earlier checks.
STEPS = {
    'policy': (rules,'645f3410c8b077e241fb3cd538db4bef4f91cea0c317e689bf60dbd7fc5c3ec9'),
    'compiled': (support,'3c5a28bdd52368e230ff0d63f0b08f727f1318299d4a4f4d2ae221ff0df34bf4'),
    'bootstrap': (apex,'3847e130939625d34e88a61d76e6f924aa66509f43fd03aac3099d72c5ffbb59'),
    'qcom': (drivers,'414063fdb58cc7d7283031359b7fff50f6acdf0bd81d1c4cac33643b97f30823'),
    'loader': (tools_pages,'adbfb67d1f0d1395758ddb3810d5392b6e7b1dac89475589e0a36e74471c5d7a'),
    'services': (extra_rc,'0c9df2bb3612967577044faa6eb0f7df253844604996b938f22eda668ddf4990'),
}

COMPLETE = {
    'vendor': ('vendor','fd9640f1eb9c051405b9382c06b5d44cb00c3884db723ceeada748c21723d1a6'),
    'further': ('system_ext','33ad819baa0108408b9b2b5fad9b2f021890f9716281ab13d507cb771efce74a'),
}

def policy(tag,trace=False):
    os.umask(0o077)
    profile=tag if tag in ('heaps','cliffs','factory','bus') else None
    storage=tag in ('clean','runtime') or profile is not None
    label='traced' if trace and tag=='services' else tag
    if storage:
        tag='further'
    check((tag in STEPS or tag in COMPLETE) and all(not Path(label+e).exists() for e in ('.serial','.trace')), 'fresh test only')
    table=manifest(Path('coverage.json').read_bytes())
    with TemporaryDirectory(dir=ROOT) as tmp:
        raw=Path(tmp)/'guest.raw'
        base=disk(raw)
        add(raw,base,table)
        populate(raw,base)
        install(raw,base,get(table))
        for name,(plan,pin) in STEPS.items():
            path=Path(plan.__name__+'.bin')
            check(path.is_file() and not path.is_symlink() and path.stat().st_size <= 70<<20,'workload input')
            data=path.read_bytes()
            check(sha256(data).hexdigest()==pin,'unexpected '+name+' fixture')
            install(raw,base,decode(table,data,plan))
            if name==tag:
                break
        if tag in COMPLETE:
            from complete import add_volume
            for stage,(name,pin) in COMPLETE.items():
                add_volume(raw,base,name,pin)
                if stage==tag:break
        if label=='runtime' or profile:
            from post_pages import post_pages
            path=Path('post_pages.bin')
            check(path.is_file() and not path.is_symlink() and path.stat().st_size==64397312,'product prefix')
            data=path.read_bytes()
            check(sha256(data).hexdigest()=='d365cff16df05eeeda47ee9fa9f362310777649d3eb40146d639c9685b0b485b','release')
            install(raw,base,decode(table,data,post_pages))
        if storage:
            from empty import populate_empty
            populate_empty(raw)
        tool='./verify'
        if profile=='bus':
            from virtual_bus import install as install_bus
            install_bus(raw)
            tool='./verify-bus'
        try:
            boot(raw,run_avb(raw,tool=tool),storage=storage,profile=profile)
        finally:
            for old,new in [('serial',label+'.serial'),('nvme.log',label+'.trace')]:
                p=raw.parent/old
                if p.is_file():
                    with Path(new).open('xb') as dest:
                        dest.write(p.read_bytes())

if __name__=='__main__':
    if sys.argv[1:] == ['traced']:
        policy('services',trace=True)
    else:
        policy(sys.argv[1])
