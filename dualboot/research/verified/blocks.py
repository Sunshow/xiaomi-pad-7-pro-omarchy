# SPDX-License-Identifier: MIT
"""Offline checks on previously supplied input. Device collection is excluded."""
import base64
import hashlib
import os
from pathlib import Path
import stat
import struct
import sys
import zlib

if __name__ != '__main__' or globals().get('__file__') != '<stdin>':
    if __name__=='__main__':
        sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'firststage'))
    from content import BLOCK, manifest, verify, LAYOUT

def selected(entry, name):
    total = entry['length']//BLOCK
    head, tail = (2048,1024) if name=='system' else (128,256)
    verify(total>head+tail,'range')
    return set(range(head)) | set(range(total-tail,total))

def index(table,choose=selected):
    for name,entry in sorted(table.items()):
        count=entry['length']//BLOCK
        pages=choose(entry,name)
        left=entry['tree']//BLOCK
        start=0
        while True:
            for i in sorted(pages):
                verify(0<=i<count,'index')
                yield name,start+i
            if count==1:
                break
            pages={i//128 for i in pages}
            count=(count+127)//128
            left-=count
            start=entry['length']//BLOCK+left
        verify(left==0,'tree')

def location(entry,idx):
    verify(0<=idx*BLOCK<entry['length']+entry['tree'],'volume bounds')
    for at,n in entry['extents']:
        if idx<n//BLOCK:
            return at + idx*BLOCK
        idx-=n//BLOCK
    raise ValueError('physical bounds')

def validate(table, pages,choose=selected):
    verify(set(pages)==set(index(table,choose)) and len(pages)<32768,'fixture coverage')
    for name,entry in sorted(table.items()):
        count=entry['length']//BLOCK
        verify(len(bytes.fromhex(entry['salt']))>0,'missing salt')
        left=entry['tree']//BLOCK
        salt=bytes.fromhex(entry['salt'])
        indexes=choose(entry,name)
        start=0
        while True:
            n=(count+127)//128
            for i in indexes:
                page=pages[name,start+i]
                if count==1:
                    expected=bytes.fromhex(entry['root'])
                else:
                    parent=pages[name,entry['length']//BLOCK+left-n+i//128]
                    pos=i%128*32
                    expected=parent[pos:pos+32]
                verify(len(page)==BLOCK and hashlib.sha256(salt+page).digest()==expected,'branch mismatch')
            if count==1:
                break
            indexes={i//128 for i in indexes}
            left-=n
            count=n
            start=entry['length']//BLOCK+left
        verify(left==0,'tree end')


def decode(table,raw,choose=selected):
    table={k:v for k,v in table.items() if choose(v,k)}
    verify(len(raw)==sum(1 for _ in index(table,choose))*BLOCK,'length')
    pages={key:raw[j*BLOCK:(j+1)*BLOCK] for j,key in enumerate(index(table,choose))}
    validate(table,pages,choose)
    return {location(table[k],i):page for (k,i),page in pages.items()}

if __name__=='__main__' and globals().get('__file__')!='<stdin>':
    table=manifest(Path(sys.argv[1]).read_bytes())
    print('planned pages',sum(1 for _ in index(table)))
    if len(sys.argv)>2:
        raw=zlib.decompress(base64.b64decode(Path(sys.argv[2]).read_bytes().strip(),validate=True))
        checked=decode(table,raw)
        print('PASS index blocks',len(checked),len(raw),hashlib.sha256(raw).hexdigest())
        with Path(sys.argv[3]).open('xb') as out:
            out.write(raw)
