# SPDX-License-Identifier: MIT
"""QEMU only. Add complete, authenticated read-only filesystems to the fixture."""
import sys
from pathlib import Path
from hashlib import sha256
sys.path.insert(0,str(Path(__file__).resolve().parent))
from disk import check, ROOT
import vendor_volume
import extension

def add_volume(raw, base, name, pin):
    check(raw.name=='guest.raw' and raw.parent.parent==ROOT and
          raw.is_file() and not raw.is_symlink() and not raw.parent.is_symlink(), 'scratch disk')
    check((name == 'vendor' or name in extension.NAMES) and base==101888*4096, 'fixed release layout')
    payload=ROOT/(name+'.signed')
    manifest=(ROOT/'coverage.json').read_bytes()
    if name == 'vendor':
        vendor_volume.validate(payload,manifest)
        desc=vendor_volume.descriptor(manifest)
    else:
        extension.validate(payload,manifest,name)
        desc=extension.fixed(manifest,name)
    h=sha256()
    remaining=desc['length']+desc['tree']
    with payload.open('rb') as src,raw.open('r+b') as dest:
        for at,width in desc['extents']:
            dest.seek(base+at)
            amount=min(remaining,width)
            remaining-=amount
            while amount:
                size=min(1<<20,amount)
                data=src.read(size)
                check(len(data)==size,'truncated '+name)
                h.update(data)
                check(dest.write(data)==size,'short write')
                amount-=size
        check(remaining==0 and not src.read(1) and h.hexdigest()==pin,'wrong contents')
    print('PASS complete', name, 'and tree')
