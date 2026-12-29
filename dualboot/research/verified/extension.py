# SPDX-License-Identifier: MIT
"""Offline checks on previously supplied input. Device collection is excluded."""
import os
import sys
import stat
import hashlib
if globals().get('__file__')!='<stdin>':
    from pathlib import Path
    if __name__=='__main__':
        sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'firststage'))
    from content import manifest, verify, BLOCK, LAYOUT, check_image, window

NAMES = {'system_ext':577605632, 'odm':1568550912, 'mi_ext':304783360, 'product':4961861632}
CHUNK = 96 << 20

def fixed(raw, name):
    verify(name in NAMES, 'system-only fixture')
    e=manifest(raw)[name]
    verify(e['length']+e['tree']==NAMES[name], 'fixture length')
    return e


def validate(path,raw,name):
    e=fixed(raw,name)
    verify(path.is_file() and not path.is_symlink() and path.stat().st_size==NAMES[name],'size')
    spans=[]
    logical=0
    for start,n in e['extents']:
        spans.append((start,start+n,logical))
        logical+=n
    with path.open('rb') as f:
        def get(n,at):
            for lo,hi,pos in spans:
                if lo<=at<at+n<=hi:
                    return os.pread(f.fileno(),n,pos+at-lo)
            raise ValueError('outside signed image')
        verify(check_image(get,e)*BLOCK==NAMES[name],'tree')
    print('PASS',name,'data and tree',NAMES[name])

if globals().get('__file__')!='<stdin>' and __name__=='__main__':
    validate(Path(sys.argv[2]),Path(sys.argv[1]).read_bytes(),sys.argv[3])
