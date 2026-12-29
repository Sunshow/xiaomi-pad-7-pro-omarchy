# SPDX-License-Identifier: MIT
"""Verify the actual system/vendor init triggers, not just service names."""
import sys
from pathlib import Path
from hashlib import sha256

FILES={
    'system__etc__init__hw__init.rc':'07ce1170b1e72db4944e01fafa331bb52d4cd30a9d39412e9ae1309b507febed',
    'etc__init__android.hardware.boot-service.qti.rc':'6fc5cb92af56344cffebbe7c23a2b9f366e1ccb0e317e014bcb1e7a624aad446',
    'etc__init__hw__init.target.rc':'570585efc8e8ced0a5142894f8bc1a8122a21a62a1a2312ec15bacf7abdc3b7d',
    'etc__fstab.qcom':'8c1fc64f768e83ae3aa9a9638e71449e9c84912bc74ff56ad7a55c2e8a082ba7',
}

def require(ok,reason):
    if not ok:raise ValueError(reason)

def read(path):
    b=path.read_bytes()
    require(sha256(b).hexdigest()==FILES[path.name],path.name)
    return b.decode().splitlines()

def commands(lines,header):
    current=None
    for i,raw in enumerate(lines,1):
        body=raw.partition('#')[0].split()
        if not body:continue
        if body[0] in ('service','on','import'):
            current=' '.join(body)
        elif current==header:
            yield i,' '.join(body)

def one(rc,header,expected):
    found=[i for i,cmd in commands(rc,header) if cmd==expected]
    require(len(found)==1,(header,expected))
    return found[0]

def check(base):
    system,boot,hardware,table=(read(base/k) for k in FILES)
    triggers=[cmd[8:] for _,cmd in commands(system,'on late-init') if cmd.startswith('trigger ')]
    stages=['early-fs','fs','post-fs','late-fs','post-fs-data','zygote-start']
    require([t for t in triggers if t in stages]==stages,'trigger order')
    one(system,'on early-fs','start vold')
    one(hardware,'on init','symlink /dev/block/platform/soc/$'+'{ro.boot.bootdevice} /dev/block/bootdevice')
    one(hardware,'on fs','mount_all /vendor/etc/fstab.qcom --early')
    one(hardware,'on late-fs','mount_all /vendor/etc/fstab.qcom --late')
    require(one(system,'on post-fs','exec - system system -- /system/bin/vdc checkpoint markBootAttempt')==685,'initial checkpoint')
    require(one(system,'on post-fs-data','exec - system system -- /system/bin/vdc checkpoint prepareCheckpoint')==825,'prepare')
    require(one(system,'on late-fs','class_start early_hal')==785,'class')
    one(boot,'service vendor.boot-qti /vendor/bin/hw/android.hardware.boot-service.qti','class early_hal')
    require(one(system,'on zygote-start','exec_start update_verifier')==1268,'verifier')
    mounts=[]
    for row in table:
        fields=row.partition('#')[0].split()
        if not fields or not fields[0].startswith('/dev/block/bootdevice/by-name/'):continue
        flags=fields[4].split(',')
        if 'wait' not in flags:continue
        name=fields[0].split('/')[-1]+('_a' if 'slotselect' in flags else '')
        mounts.append((name,'late' if 'latemount' in flags else 'early','formattable' in flags))
    require([n for n,mode,_ in mounts if mode=='early']==
            ['persist','modem_a','dsp_a','bluetooth_a','qmcs','spunvm'],'mount list')
    require([n for n,mode,_ in mounts if mode=='late']==['userdata'],'late mount')
    print('PASS system triggers',stages,'Boot HAL in late-fs, update_verifier in zygote-start')
    print('Expected waits (partition, stage, formattable)',mounts)
    return mounts

if __name__=='__main__':
    check(Path(sys.argv[1]))
