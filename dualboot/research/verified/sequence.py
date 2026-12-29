# SPDX-License-Identifier: MIT
"""Check milestones rather than inferring service startup from parsed paths."""
import sys
from pathlib import Path
import re
sys.path.insert(0,str(Path(__file__).resolve().parent))
from proof import manifest, verify, evidence

SETUP = (
    "init: init first stage completed!",
    "init: Opening SELinux policy",
    "init: Compiling SELinux policy",
    "init: Loading SELinux policy",
    "init: init second stage started!",
)
RULES = [
    '/vendor/etc/init/hw/init.qcom.rc','/vendor/etc/init/hw/init.target.rc',
    '/vendor/etc/init/android.hardware.boot-service.qti.rc',
    '/system/etc/init/update_engine.rc','/system/etc/init/update_verifier.rc'
]
APEX = {'com.android.runtime','com.android.tzdata','com.android.i18n','com.android.vndk.v34'}

def order(log,markers):
    pos=0
    for m in markers:
        verify(log.count(m)==1 and log.find(m,pos)>=0,'out of sequence or duplicate '+m)
        pos=log.index(m,pos)+len(m)
    return pos

BOARD = ('heaps', 'cliffs', 'bus')
ADVANCED = ('vendor', 'further', 'clean', 'runtime', *BOARD)
LATE = ('services', 'traced', *ADVANCED)
STOPS = {'vendor':(4,140066),'system':(0,379989), 'policy':(4,139935), 'compiled':(4,139935),
         **dict.fromkeys(('bootstrap','qcom','loader','services','traced'),(5,331084))}
SELFTEST = 'boringssl_self_test64_vendor'
GRAPHICS = 'vendor_qti_graphics_boot'
QCV = 'exec 2 (/vendor/bin/init.qti.qcv.sh)'
AUDIO = 'vendor.audioadsprpcd_audiopd'
ACTION = 'processing action (init) from (/system/etc/init/hw/init.rc:135)'

def parse(text,t,stage):
    verify(stage in STOPS or stage in ADVANCED,'unknown log')
    evidence(text,t)
    verify('OK_NOT_SIGNED' in text and 'Fallback to built-in hashtree for /system' in text,
           'offline footer vs signed metadata')
    if stage in ('system','policy'):
        order(text,SETUP[:3 if stage=='policy' else 1])
        verify('init second stage started!' not in text,'unexpected stage')
    else:
        pos=order(text,SETUP)
        for path in RULES:
            verify('init: Parsing file '+path+'...' in text[pos:],'missing rc '+path)
        services=re.findall(r"init: \.\.\. started service '([^']+)' has pid [0-9]+",text)
        verify({'ueventd','apexd-bootstrap'}<=set(services),'missing bootstrap service')
        verify('ueventd: ueventd started!' in text,'ueventd child')
        print('PASS second stage, parsed 5 rc paths, started services',len(services))
        if stage in ('bootstrap','qcom','loader',*LATE):
            activated=set(re.findall(r'apexd-bootstrap: Successfully mounted package \S+ on /apex/([a-z0-9.]+)@',text))
            verify(activated==APEX,'APEX names')
            # After /data processing starts, init can rebuild the linker
            # namespace. Only the bootstrap action belongs in this check.
            early=text.partition('processing action (late-init) from (/system/etc/init/hw/init.rc:634)')[0]
            order(early,('apexd-bootstrap: Activated 4 packages.',
                        'linkerconfig generated /linkerconfig with mounted APEX modules info',
                        'processing action (early-init) from (/vendor/etc/init/hw/init.qcom.rc:68)',
                        "init: starting service 'exec 1 (/vendor/bin/modprobe"))
            print('PASS bootstrap APEX=4, linkerconfig, QCOM early-init')
    if stage in ('qcom','loader',*LATE):
        order(text,("processing action (early-init) from (/vendor/etc/init/hw/init.target.rc:69)",
                    "init: starting service 'gki.modprobe'..."))
        verify('gki.modprobe' in services,'gki service')
        if stage in ('loader',*LATE):
            verify(re.search(r"Service 'gki.modprobe' \(pid \d+\) exited with status 0",text),'GKI script did not finish')
            verify('vendor.modprobe' in services and 'prng_seeder' in services,'vendor phase')
    if stage in LATE:
        for name in (SELFTEST, GRAPHICS, QCV):
            verify(name in services and re.search(
                r"init: Service '"+re.escape(name)+r"' \(pid \d+\) exited with status 0\b",text),
                'missing successful exit '+name)
        verify(AUDIO in services,'audio start')
        order(text,("init: starting service '"+SELFTEST+"'",
                    "init: starting service '"+GRAPHICS+"'",
                    "init: starting service '"+QCV+"'",
                    "init: starting service '"+AUDIO+"'", ACTION))
        if stage in ADVANCED:
            managers=('logd','lmkd','servicemanager','hwservicemanager','vndservicemanager')
            verify(set(managers)<=set(services),'missing manager')
            order(text,(ACTION,*(f"init: ... started service '{name}' has pid" for name in managers),
                        'processing action (init) from (/vendor/etc/init/hw/init.qti.ufs.rc:29)'))
            print('PASS logd, lmkd and three service manager processes started')
        if stage in STOPS:
            for name in ('vendor.boot-qti','update_engine','update_verifier'):
                verify(name not in services and "starting service '"+name+"'" not in text,
                       'service observed '+name)
            verify(text.index(ACTION)<text.index('Restarting system with command'),
                   'expected init before reset')
            print('PASS vendor self-test, graphics, QCV, audio launch, init action; no Boot HAL start in log')
    if stage in STOPS:
        dev,block=STOPS[stage]
        order(text,('metadata block %d is corrupted'%block,
                    "Restarting system with command 'dm-verity device corrupted'"))
        verify('verity: 254:%d: metadata block'%dev in text,'unexpected incomplete volume')
        print('PASS incomplete snapshot stopped',stage)
    return True

def main(d):
    t=manifest((d/'../../m42/stock/coverage.json').read_bytes())
    for stage in STOPS:
        parse((d/(stage+'.serial')).read_text(),t,stage)
    full=(d/'bootstrap.serial').read_text()
    for bad in ('init second stage started!',RULES[2], 'Activated 4 packages.',
                'Loading SELinux policy','started service \'apexd-bootstrap\' has pid',
                'restart_on_corruption',t['system']['root']):
        try:
            parse(full.replace(bad,'REMOVED'),t,'bootstrap')
        except ValueError:
            continue
        raise AssertionError('accepted missing marker')
    last=(d/'traced.serial').read_text()
    for edit in [last.replace(name,'CHANGED') for name in
                 (SELFTEST, GRAPHICS, QCV, AUDIO, ACTION, '331084','dm-verity device corrupted')] + [
                 last + "init: starting service 'vendor.boot-qti'...",
                 last + "init: ... started service 'update_engine' has pid 400"]:
        try:
            parse(edit,t,'traced')
        except ValueError:
            continue
        raise AssertionError('accepted contradictory trace')
    after=(d/'vendor.serial').read_text()
    for name in ('servicemanager','hwservicemanager','vndservicemanager'):
        try:
            parse(after.replace(f"started service '{name}' has pid","removed"),t,'vendor')
        except ValueError:
            continue
        raise AssertionError('accepted missing service manager')
    print('PASS',len(STOPS),'runs and 19 inconsistent log controls')

if __name__=='__main__':
    main(Path(sys.argv[1]))
