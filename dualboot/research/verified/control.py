# SPDX-License-Identifier: MIT
"""Offline checks for init, vendor module status, discovery and HAL failures."""
from pathlib import Path
import re
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from requests import CMD, READ, layout
from sequence import order, verify
from storage_check import HAL, observed
from virtual_bus import sample
from hashlib import sha256

MISSING='msm_sysstats: Unknown symbol qcom_is_dma_buf_file (err -2)'
DRIVER='modprobe: Loaded kernel module /vendor/lib/modules/msm_sysstats.ko'
WAIT='processing action (post-fs) from (/vendor/etc/init/hw/init.qti.kernel.rc:62)'
READY='start_waiting_for_property("vendor.all.modules.ready", "1"): already set'
LATE='processing action (late-fs) from (/system/etc/init/hw/init.rc:774)'
NEED='Calling: /system/bin/vdc checkpoint needsCheckpoint'
LOOKUP='android.hardware.boot.IBootControl/default'
BAD_INIT='android.hardware.boot-service.qti: Check failed: bootcontrol_init()'
NO_MISC='Could not read merge status: failed to stat /dev/block/bootdevice/by-name/misc try 1:'
DENIAL='scontext=u:r:hal_bootctl_default:s0 tcontext=u:object_r:block_device:s0 tclass=blk_file permissive=0'
MODS={'debug_symbol','gh_arm_drv','gh_msgq','gh_dbl','gh_rm_drv','qcom-scm',
      'secure_buffer','mem_buf_dev','msm_dma_iommu_mapping','qcom_dma_heaps'}


def factory(d):
    text=(d/'factory.serial').read_text()
    order(text,("Failed to insmod '/lib/modules/gunyah_qcom.ko' with args '': No such device",
                'init: Failed to load kernel modules',
                'Kernel panic - not syncing: Attempted to kill init!'))
    verify('init first stage completed!' not in text and HAL not in text,'unexpected completion')
    # This failure happens too early for requests.account's required coverage.
    lines=(d/'factory.trace').read_text().splitlines()
    _,end=layout(True)
    expected=list(range(6))+[end]+list(range(end-4,end))
    verify(len(lines)==2*len(expected),'factory command count')
    for i,lba in enumerate(expected):
        cmd=CMD.fullmatch(lines[2*i])
        read=READ.fullmatch(lines[2*i+1])
        verify(cmd and read and cmd[1]==read[1] and (read[2],read[3])==('1','4096')
               and int(read[4],16)==lba,'unrecognized early request')
    print('PASS stock vendor archive halted on unavailable Gunyah, 11 synthetic GPT reads')


def hardware(d):
    pins=('3e51cf2be0db6a3a290a35703178b21eef85f633fde7cf99e2f48b120efe8e34',
          'f706841d35ba299d585e916b1a113f0dbe3fc6d6f3b68f396cbb4405bc3dc5c1',
          '1a797c59b4ef17151c3ade0c25273a127133f81840f1be00eb37640a27e693a8')
    verify(tuple(sha256(buf).hexdigest() for buf in sample())==pins,'synthetic headers or misc')
    for kind,ident,driver,disk in [('UFS','0013','none','0'),
                                  ('NVMe','0010','../../../../../bus/pci/drivers/nvme','1')]:
        text=(d/('transport-'+kind+'.log')).read_text()
        order(text,('pci 0000:00:01.0: [1b36:'+ident+']','LAB observed','reboot: Power down'))
        rows=re.findall(r'^LAB (\w+) t=(\d+) driver=(\S+) disk=([01])$',text,re.M)
        verify(rows==[(kind,str(i),driver,disk) for i in range(11)] and 'Kernel panic' not in text,
               'transport observations')
    print('PASS fixture hashes and all 22 transport observations')


def phase(text,stage):
    start=re.findall(r"init: \.\.\. started service 'vendor\.modprobe' has pid (\d+)",text)
    verify(len(start)==1,'module process')
    rc=1 if stage=='runtime' else 0
    finish=f"init: Service 'vendor.modprobe' (pid {start[0]}) exited with status {rc} "
    order(text,(finish,WAIT))
    if stage=='runtime':
        verify(text.count(MISSING)==2 and text.rindex(MISSING)<text.index(finish) and
               not any(s in text for s in (DRIVER,READY,LATE,HAL,NEED,LOOKUP)),
               'unexpected dependency failure or late-fs trace')
        return
    names=re.findall(r'init: Loaded kernel module /lib/modules/([^/ ]+)\.ko\b',text)
    verify(len(names)==10 and set(names)==MODS and MISSING not in text,'dependency subset')
    order(text,('init: Loaded kernel module /lib/modules/qcom_dma_heaps.ko',
                'init first stage completed!',DRIVER,finish,WAIT,READY,LATE,NEED))
    first=re.search(re.escape(HAL)+r' (\d+)',text)
    verify(first and text.index(LATE)<first.start()<text.index(NEED),'first HAL launch')
    vold=re.search(r"init: \.\.\. started service 'vold' has pid (\d+)",text)
    verify(vold,'vold pid')
    caller=f'Caller(pid={vold[1]},uid=0,sid=u:r:vold:s0) '
    found=caller+'Found '+LOOKUP+' in device VINTF manifest.'
    missing=caller+'Could not find '+LOOKUP+' in the VINTF manifest.'
    expected,opposite=(missing,found) if stage=='heaps' else (found,missing)
    verify(expected in text and opposite not in text and text.index(expected)>text.index(NEED),
           'wrong manifest observation')
    pid=first[1]
    thread=f'T{pid}] android.hardware.boot-service.qti: '
    why='Permission denied' if stage=='bus' else 'No such file or directory'
    order(text,(thread+NO_MISC+' '+why,'T'+pid+'] '+BAD_INIT))
    verify(text.index(thread+NO_MISC)>first.start(), 'failure before launch')
    if stage=='bus':
        denied=[line for line in text.splitlines() if DENIAL in line and
                'path="/dev/block/nvme0n1p17"' in line and 'denied  { getattr }' in line]
        verify(len(denied)==10 and 'host bridge /soc/pcie@10000000 ranges:' in text and
               'p14 p15 p16 p17' in text, 'platform path or policy denial')
    if stage in ('cliffs','bus'):
        verify(f'T{vold[1]}] ServiceManagerCppClient: Waited one second for '+LOOKUP in text,
               'missing wait from vold')


def review(d,stage):
    text=observed(d,stage)
    phase(text,stage)
    controls=['vendor.modprobe',WAIT]
    if stage=='runtime':
        controls.append(MISSING)
    else:
        controls.extend([DRIVER, 'qcom-scm.ko', READY, LATE, HAL, NEED, LOOKUP])
        controls.extend([NO_MISC,BAD_INIT])
        if stage=='bus':
            controls.extend([DENIAL,'nvme0n1p17','host bridge /soc/pcie@10000000'])
    for marker in controls:
        try:
            phase(text.replace(marker,'OMITTED'),stage)
        except ValueError:
            continue
        raise AssertionError('accepted missing event '+marker)
    print('PASS',stage,'vendor and discovery observations, missing event controls',len(controls))


if __name__=='__main__':
    root=Path(sys.argv[1])
    factory(root)
    hardware(root)
    for stage in sys.argv[2:]:
        verify(stage in ('runtime','heaps','cliffs','bus'),'unknown control')
        review(root,stage)
