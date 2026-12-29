# SPDX-License-Identifier: MIT
"""Compare unmodified GKI driver binding on two ephemeral virt buses."""
from pathlib import Path
import os
import re
import sys
import subprocess
from tempfile import TemporaryDirectory
sys.path.insert(0,str(Path(__file__).resolve().parent))
from disk import ROOT, read, check

def test(kind):
    os.umask(0o077)
    q='/usr/bin/qemu-system-aarch64'
    read(q,'819ec1020c52a5a951f22d3c9ef5bdddef7c0dd61c589dc0fc8edb2ba311bbb2')
    read('gki.raw','276924ebf7ce7594dadb2fea9bae554ec8ebd9447b67d091c99840c0da80ecd1')
    compiler=Path('/usr/bin/gcc').resolve(strict=True)
    read(compiler,'12e0b13fbf7cdf59370787d592b893331513482b1b4dd8a860f5bd96c9cd4cad')
    read('/usr/bin/lz4','81182486af7f01a69c2b704ce974ee843952eaa344fa75503c92e80bd9eed419')
    probe=ROOT.parent/'probe'
    read(probe/'diskless.py','8953db37a4bd5b4290de7faefc992a11405c3f228645a763a2af3805c641d0c5')
    sys.path.append(str(probe))
    from diskless import archive
    devices={'UFS':['ufs,id=ctrl,serial=synthetic,addr=0x1','ufs-lu,drive=sim,bus=ctrl,lun=0'],
             'NVMe':['nvme,drive=sim,serial=synthetic,addr=0x1,logical_block_size=4096,physical_block_size=4096']}
    check(kind in devices,'virtual storage type')
    output=ROOT/('transport-'+kind+'.log')
    check(not output.exists(),'existing result')
    with TemporaryDirectory(dir=ROOT) as tmp:
        p=Path(tmp)
        subprocess.run([compiler,'-std=gnu11','-O2','-static','-Wall','-Wextra','-Werror',
                        ROOT/'transport.c','-o',p/'observer'],cwd=p,check=True,timeout=20)
        (p/'initrd').write_bytes(archive([('dev',0o40755,b'',0,0),('dev/console',0o20600,b'',5,1),
            ('sys',0o40755,b'',0,0),('init',0o100755,(p/'observer').read_bytes(),0,0)]))
        with (p/'empty.raw').open('xb') as f:
            f.truncate(64<<20)
        args=[q,'-no-user-config','-nodefaults','-machine','virt,accel=tcg,gic-version=3,virtualization=on',
              '-cpu','cortex-a710','-smp','2','-net','none','-display','none','-monitor','none',
              '-serial','file:serial','-m','2048','-no-reboot','-kernel',str(ROOT/'gki.raw'),'-initrd','initrd',
              '-append','console=ttyAMA0 earlycon=pl011,0x09000000 loglevel=7 ignore_loglevel init=/init panic=1',
              '-drive','file=empty.raw,format=raw,if=none,id=sim,snapshot=on']
        for dev in devices[kind]:
            args+=['-device',dev]
        subprocess.run(args,check=True,cwd=p,stdin=subprocess.DEVNULL,timeout=35)
        data=(p/'serial').read_bytes()
        with output.open('xb') as f:f.write(data)
        text=data.decode(errors='replace').replace('\r','')
        rows=re.findall(r'^LAB '+kind+r' t=(\d+) driver=(\S+) disk=([01])$',text,re.M)
        check('Kernel panic' not in text and 'LAB observed' in text and
              [int(t) for t,_,_ in rows]==list(range(11)), 'incomplete observation')
        print('PASS',kind,'sysfs observations',len(rows),'start/end',rows[0],rows[-1])

if __name__=='__main__':
    test(sys.argv[1])
