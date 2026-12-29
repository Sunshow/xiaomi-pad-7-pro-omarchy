# SPDX-License-Identifier: MIT
"""Select product runtime files and ODM startup scripts from a pinned catalog."""
from pathlib import Path
import stat
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from files import scan

def select(img,unused):
    root=img.directory(img.root)
    if 'bin' not in root:return []
    bins=img.directory(root['bin'])
    if 'vendor.qti.qvirt-service_rs' in bins:
        dirs=('bin','lib64','etc','etc/init','etc/selinux','etc/vintf')
    elif 'init.mi.serial.sh' in bins:
        dirs=('bin','etc/init','etc/init/hw','etc/vintf')
    else:
        return []
    results=[]
    for path in dirs:
        nid=img.root
        for part in path.split('/'):
            nid=img.directory(nid).get(part)
            if not nid:break
        if not nid or not stat.S_ISDIR(img.inode(nid)[1]):continue
        for name,child in sorted(img.directory(nid).items()):
            if name in ('.','..'):continue
            if 'init.mi.serial.sh' in bins and path=='bin' and not name.startswith('init.mi.'):
                continue
            _,mode,n,_,_,kind=img.inode(child)
            if stat.S_ISREG(mode) and 0<n<=20<<20:
                results.append((path+'/'+name,n,child))
    return results

if __name__=='__main__':scan(selector=select,output='post.json')
