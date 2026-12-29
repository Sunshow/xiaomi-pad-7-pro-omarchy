# SPDX-License-Identifier: MIT
"""Separate Android process creation, metadata handling and actual NVMe I/O."""
from pathlib import Path
import sys
import re
sys.path.insert(0,str(Path(__file__).resolve().parent))
from sequence import parse, manifest, verify, order, BOARD
from snapshot import inventory
from windows import hits
from gaps import analyze

MOUNT='__mount(source=/dev/block/by-name/metadata,target=/metadata,type=f2fs)=0: Success'
DECLARATION='init: Parsing file /vendor/etc/init/android.hardware.boot-service.qti.rc...'
FORMAT='fs_mgr_do_format: Format /dev/block/by-name/metadata'
LATE_INIT='processing action (late-init) from (/system/etc/init/hw/init.rc:634)'
EARLY_FS='processing action (early-fs) from (/system/etc/init/hw/init.rc:672)'
FS='processing action (fs) from (/vendor/etc/init/hw/init.target.rc:110)'
VOL="init: ... started service 'vold' has pid"
HAL="init: ... started service 'vendor.boot-qti' has pid"
DENIED='denied  { read write } for  comm="make_f2fs" name="nvme0n1p15"'
FAILED="make_f2fs terminated by exit(255)"
SKIP="Skipping '/dev/block/bootdevice/by-name/{}' during mount_all"

def filesystem(text,stage):
    verify(stage in ('further','clean','runtime',*BOARD),'unexpected run')
    order(text,('init first stage completed!',DECLARATION,LATE_INIT,EARLY_FS,VOL,FS))
    if stage!='clean':
        verify('device-mapper: verity: 254:' not in text,'sparse volume not ready')
    if stage=='further':
        verify(MOUNT not in text and HAL not in text,'unexpected blank-disk milestone')
        order(text,(FS,FORMAT,DENIED,FAILED,SKIP.format('persist'),SKIP.format('modem_a')))
    else:
        order(text,(MOUNT,'init first stage completed!',EARLY_FS,FS))
        verify(FORMAT not in text,'unexpected format')
        skipped=['persist','modem_a','dsp_a','bluetooth_a','qmcs','spunvm']
        post='processing action (post-fs) from (/system/etc/init/hw/init.rc:679)'
        checkpoint='/system/bin/vdc checkpoint markBootAttempt'
        order(text, (FS, *(SKIP.format(name) for name in skipped),post,
                     'action=post-fs (/system/etc/init/hw/init.rc:685)'))
        match=re.search(r"init: \.\.\. started service 'exec (\d+) \("+checkpoint+r"\)' has pid (\d+)",text)
        verify(match,'checkpoint not started')
        exited=f"Service 'exec {match[1]} ({checkpoint})' (pid {match[2]}) exited with status 0 "
        order(text,(post,match[0],exited))
        if stage=='clean':
            order(text,(exited,'verity: 254:1: metadata block 1202038 is corrupted',
                        "Restarting system with command 'dm-verity device corrupted'"))
            verify(HAL not in text,'unexpected late service')
        print('PASS six hardware waits and checkpoint markBootAttempt exit 0')
    print('PASS',stage,'metadata '+('mounted F2FS' if stage!='further' else 'unformatted, attempted format denied'),
          'and vold started')

def observed(d,stage):
    t=manifest((d/'../../m42/stock/coverage.json').read_bytes())
    text=(d/(stage+'.serial')).read_text()
    parse(text,t,stage)
    filesystem(text,stage)
    lines=(d/(stage+'.trace')).read_text().splitlines()
    reads,total,targets,writes,flushes,discards=inventory(lines,bus=stage=='bus')
    data=hits(d,lines)
    holes=analyze(d,stage)
    missing={k:v for (k,kind),v in holes.items() if kind=='data' and v}
    if stage=='clean':
        verify(missing=={'product':{4788,4789,4879,16389,16390}},'unexplained reads')
        verify((reads,total,writes,flushes,discards)==(1756,52183040,[],0,[]),'unexpected snapshot operations')
    else:
        verify(not missing,'absent data')
    if stage=='further':
        verify((reads,total,writes,flushes,discards)==(1728,51785728,[],0,[]),'baseline NVMe')
        verify(data==dict(audio=1,boot_hal=0,boot_lib=0,recovery_lib=0),'baseline reads')
    if stage=='runtime':
        verify((reads,total,flushes)==(2544,71925760,1) and writes==[
            (2397,5633,1),(2398,4097,17),(2399,1024,2),(2401,1026,1)] and
            discards==[(2402,((4096,1),(5632,1)))],'runtime I/O baseline')
        verify(data==dict(audio=1,boot_hal=0,boot_lib=0,recovery_lib=0),'pre-HAL reads')
    if stage in BOARD:
        verify(data==dict(audio=1,boot_hal=4,boot_lib=25,recovery_lib=18),'HAL ranges')
        verify(not targets.get('misc') and len(writes)==4 and sum(n for _,_,n in writes)==25
               and flushes==1 and [ranges for _,ranges in discards]==[((4096,1),(5632,1))],
               'unexpected metadata I/O or misc read')
    print('OBSERVED',stage,reads,'reads',total,'bytes',len(writes),'metadata writes',
          flushes,'flushes',len(discards),'discards',data)
    return text

def negative(text):
    for marker in (DECLARATION,EARLY_FS,VOL,FS,FORMAT,DENIED,FAILED,SKIP.format('modem_a')):
        try:
            filesystem(text.replace(marker,'REMOVED'),'further')
        except ValueError:
            continue
        raise AssertionError('missing event accepted '+marker)
    print('PASS eight missing-event controls')

if __name__=='__main__':
    base=Path(sys.argv[1])
    negative(observed(base,'further'))
    text=observed(base,'clean')
    for marker in (MOUNT,'markBootAttempt',SKIP.format('qmcs'),SKIP.format('spunvm'),'1202038'):
        try:
            filesystem(text.replace(marker,'CHANGED'),'clean')
        except ValueError:
            continue
        raise AssertionError('bad post-fs trace')
    print('PASS five incomplete F2FS or checkpoint controls')
    for tag in sys.argv[2:]:
        observed(base,tag)
