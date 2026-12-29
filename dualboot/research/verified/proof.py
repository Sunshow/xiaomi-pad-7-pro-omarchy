# SPDX-License-Identifier: MIT
"""Offline assertions on stock Android first-stage traces. No device access."""
from pathlib import Path
import re
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'firststage'))
from content import manifest, verify

TARGETS = {
    '/system':'system','/system_ext':'system_ext','/product':'product',
    '/mnt/vendor/mi_ext':'mi_ext','/vendor':'vendor','/vendor_dlkm':'vendor_dlkm',
    '/system_dlkm':'system_dlkm','/odm':'odm',
}
def evidence(text, table, mounts=8):
    def once(name):
        verify(text.count(name)==1,name)
        return text.index(name)
    start=once('init first stage started!')
    success=once('Returning avb_handle with status: Success')
    verify(start<success and 'Failed to verify vbmeta digest' not in text,'AVB')
    mapped=re.findall(r'Created logical partition (\S+) on device /dev/block/(dm-\d+)',text)
    expected={k+'_a' for k in table} | {'odm_a-cow','product_a-cow'}
    verify(len(mapped)==10 and set(dict(mapped))==expected and len(set(dict(mapped).values()))==10,'slot selection')
    names={v:k[:-2] for k,v in mapped if k.endswith('_a')}
    verify(text.count('Built verity table:')==mounts and
           text.count('mounted with root inode')==mounts,'verity or mount count')
    rows=re.findall(r"Built verity table: '1 /dev/block/(dm-\d+) /dev/block/\1 4096 4096 (\d+) (\d+) sha256 ([0-9a-f]+) ([0-9a-f]+) ([^']+)'",text)
    actual=re.findall(r'__mount\(source=/dev/block/(dm-\d+),target=([^,]+),type=erofs\)=0: Success',text)
    verify(len(rows)==len(actual)==mounts and len(dict(actual))==mounts,'table/mount count')
    verify({k for dev,k in actual}==set(list(TARGETS)[:mounts]),'mount targets')
    lower=success
    for (src,count,tree,root,salt,opts),(dm,target) in zip(rows,actual):
        name=TARGETS[target]
        desc=table[name]
        verify(names[src]==name and int(count)*4096==desc['length'] and count==tree and
               root==desc['root'] and salt==desc['salt'],'descriptor '+name)
        verify('restart_on_corruption' in opts.split() and 'ignore_corruption' not in opts,'mode')
        hit=once("Built verity table: '1 /dev/block/"+src+" ")
        erofs=once('erofs: (device '+dm+'): mounted with root inode')
        end=once('target='+target+',type=erofs)=0: Success')
        verify(lower<hit<erofs<end,'order')
        if name=='system':
            switch=once("Switching root to '/system'")
            verify(end<switch,'switch order')
        lower=end
    if mounts==8:
        done=once('init first stage completed!')
        verify(lower<done and 'Failed to mount required partitions early' not in text,'completion')
        for error in ('is corrupted','Kernel panic','Restarting system'):
            verify(error not in text[:done],'premature reset')
        print('PASS first-stage completed, A mappings=10, signed tables=8, EROFS mounts=8')
    else:
        verify('init first stage completed!' not in text,'unexpected completion')
        print('PASS only system mounted before incomplete sample halted')

def check_run(d):
    table=manifest((d/'../../m42/stock/coverage.json').read_bytes())
    for fname,n,block in [('sparse.log',1,206920),('branch.serial',8,206933)]:
        log=(d/fname).read_text()
        evidence(log,table,n)
        verify('metadata block %s is corrupted'%block in log and
               "Restarting system with command 'dm-verity device corrupted'" in log,'sparse response')
        verify('init second stage started' not in log,'stage')
    tests=(d/'tests.log').read_text()
    verify(tests.count('PASS rejection')==20 and tests.count('PASS unmodified duplicate')==2 and
           tests.count('PASS verified metadata=4 payloads=5 floors=4 bytes=12928')==4 and
           tests.count('PASS three modified page sets rejected')==1,'test count')
    print('PASS 2 builds, 4 complete results, 20 rejections, 3 data controls')

if __name__=='__main__':
    check_run(Path(sys.argv[1]))
