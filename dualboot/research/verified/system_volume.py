# SPDX-License-Identifier: MIT
"""Offline checks on previously supplied input. Device collection is excluded."""
import sys
import struct

SIGNED = 847466496+6680576
START = 6527385600
SIZE = 863723520
TAIL = 65536
META = 860905472


def validate_system(path,raw):
    entry=manifest(raw)['system']
    verify(entry['extents']==[[START,SIZE]] and path.is_file() and not path.is_symlink() and
           path.stat().st_size==SIGNED+TAIL+BLOCK,'bounded copy')
    with path.open('rb') as f:
        verify(check_image(lambda n,at:os.pread(f.fileno(),n,at-START),entry)*BLOCK==SIGNED,'system')
        f.seek(SIGNED)
        tail=f.read(TAIL)
        meta=f.read(BLOCK)
    print('PASS system data and tree bytes',SIGNED,'AVB tail separate',len(tail))
    if tail[-64:-60]==b'AVBf':
        major,minor,size,at,length=struct.unpack_from('>IIQQQ',tail,len(tail)-60)
        print('footer version',major,minor,'payload',size,'metadata',at,length)
        verify(major==1 and size==entry['length'] and at==META and length==832 and SIGNED<=META<SIZE-TAIL-BLOCK,'metadata range')
        verify(len(meta)==BLOCK and meta[:4]==b'AVB0','metadata')
    else:
        raise ValueError('AVB footer absent')

if globals().get('__file__')!='<stdin>':
    import os
    from pathlib import Path
    if __name__=='__main__':
        sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'firststage'))
    from content import check_image,manifest,verify,BLOCK
    if __name__=='__main__':
        validate_system(Path(sys.argv[2]),Path(sys.argv[1]).read_bytes())
