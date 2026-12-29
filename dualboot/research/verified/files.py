# SPDX-License-Identifier: MIT
"""Select system policy and service configuration extents from verified EROFS indices."""
from pathlib import Path
from tempfile import TemporaryDirectory
import re
import sys
import subprocess
import json

sys.path.insert(0,str(Path(__file__).resolve().parent))
from disk import ROOT,read,manifest,check,BLOCK
from blocks import decode,location
from catalog import catalog
read('index.py','e4fc035bd8bf99288f615fa79caed0617cc02cbe63c47d3cbf21a51349b8cedc')
from index import Index
import stat

def get(table):
    data=Path('catalog.bin').read_bytes()
    from hashlib import sha256
    check(sha256(data).hexdigest()=='31fe5259573331c8799ecdfbf42ce424a54430640135489220e6a0d9325359d1','catalog')
    return decode(table,data,catalog)

def choose(img,extended=False):
    wanted=[]
    more=('etc/selinux/mapping','etc/selinux/selinux_denial_metadata') if extended else ()
    for path in ('etc/selinux',*more,'etc/init','etc/init/hw','etc/vintf','etc/vintf/manifest',
                 'etc','etc/ueventd.rc',''):
        nid=img.root
        for item in path.split('/') if path else ():
            nid=img.directory(nid).get(item)
            if not nid:break
        if not nid or not stat.S_ISDIR(img.inode(nid)[1]):
            continue
        entries=img.directory(nid)
        for name,child in sorted(entries.items()):
            if name in ('.','..'):continue
            if not (path.startswith('etc/selinux') or name.endswith(('.rc','.prop')) or
                    name in ('fstab.qcom','prop.default','manifest.xml','compatibility_matrix.xml') or
                    ('vintf' in path and name.endswith('.xml'))):
                continue
            off,mode,n,_,_,kind=img.inode(child)
            if not stat.S_ISREG(mode) or not n: continue
            check(n<=8<<20 and kind in (0,1,2,3),'file geometry')
            wanted.append(((path+'/'+name).lstrip('/'),n,child))
    return wanted

def scan(extended=False,selector=choose,output=None):
    read('dump.erofs','d18484b7fa091df47b999e4ab0ba50169e4696f3bec3566c3621e80cb0e3f540')
    table=manifest(Path('coverage.json').read_bytes())
    pages=get(table)
    result={}
    for name,d in table.items():
        if not catalog(d,name):continue
        class Unknown(Exception):pass
        def query(at,n):
            p=location(d,at//BLOCK)
            if p not in pages:
                raise Unknown((name,at//BLOCK))
            return pages[p]
        img=Index(query,d['length'])
        wanted=selector(img,extended)
        print(name,'files',len(wanted),'policy',sum(path.startswith("etc/selinux/") for path,_,_ in wanted))
        selected=set()
        with TemporaryDirectory(dir=ROOT) as folder:
            path=Path(folder)/'disk'
            with path.open('xb') as f:
                f.truncate(d['length'])
                for i in sorted(catalog(d,name)):
                    f.seek(i*BLOCK)
                    f.write(query(i*BLOCK,BLOCK))
            for filename,size,nid in wanted:
                out=subprocess.check_output(['./dump.erofs','-e','--path=/'+filename,path],text=True,timeout=4)
                check('regular file' in out and re.search(r'Size:\s*'+str(size)+r'\s',out)
                      and re.search(r'NID:\s*'+str(nid)+r'\s',out),'file identity')
                rows=re.findall(r'^\s*(\d+):\s*(\d+)\.\.\s*(\d+)\s*\|\s*(\d+)\s*:\s*(\d+)\.\.\s*(\d+)\s*\|\s*(\d+)',out,re.M)
                end=0
                for j,row in enumerate(rows):
                    idx,a,b,n,x,y,m=map(int,row)
                    # Uncompressed files can report an allocated final block.
                    padded=(j==len(rows)-1 and a<size<b and n==m and
                            b==(size+BLOCK-1)//BLOCK*BLOCK and not x%BLOCK)
                    check(idx==j and a==end and b-a==n and (b<=size or padded) and
                          y-x==m and 0<=x<y<=d['length'],'extent')
                    selected.update(range(x//BLOCK,(y+BLOCK-1)//BLOCK))
                    end=min(b,size)
                check(end==size,'complete')
        new=selected-catalog(d,name)
        if extended:
            from rules import rules
            new -= rules(d,name)
        print(name,'new blocks',len(new))
        if new:result[name]=sorted(new)
    with Path(output or ('mapping.json' if extended else 'wanted.json')).open('x') as output:
        json.dump(result,output,sort_keys=True)

if __name__=='__main__':
    scan()
    scan(True)
