# SPDX-License-Identifier: MIT
"""Boot-time shell helpers from the same immutable vendor volume."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from files import scan
import stat

def select(img,unused):
    items=img.directory(img.root)
    paths=[]
    if not 'bin' in items:return paths
    entries=img.directory(items['bin'])
    if not {'vendor_modprobe.sh','system_dlkm_modprobe.sh'}<=entries.keys():return paths
    for n in ('toybox_vendor','vendor_modprobe.sh','system_dlkm_modprobe.sh','logwrapper','getprop','setprop',
              'sh','awk','grep','sed','cat','sort','cut','tr','xargs','uname','lsmod','modprobe','linker64',
              'init.qcom.post_boot.sh','ip','mkdir','ls','hwclock','wait_for_keymaster','mount'):
        if n not in entries: continue
        off,mode,size,start,h,fmt=img.inode(entries[n])
        if stat.S_ISREG(mode) and 0<size<=2<<20:
            paths.append(('bin/'+n,size,entries[n]))
    return paths

if __name__=='__main__':
    scan(selector=select,output='helpers.json')
