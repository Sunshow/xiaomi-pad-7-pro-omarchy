# SPDX-License-Identifier: MIT
"""Use a diskless QEMU guest to exercise only the factory slot queries."""
from hashlib import sha256
from pathlib import Path
import os
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0,str(Path(__file__).resolve().parent))
from pick import ROOT, STOCK, isolated, pin, require

def build(tmp, smoke, binder):
    for name, digest in [
        ('/usr/bin/gcc','12e0b13fbf7cdf59370787d592b893331513482b1b4dd8a860f5bd96c9cd4cad'),
        ('/usr/bin/clang-18','6d99f6207153b8b2063ace5d2a6177debaf6a6b6f31649e03afac07b98ba0b4d'),
        ('/usr/bin/ld.lld-18','f8835e48488195c65fb3dcb946053284ddf6b1369922893785209a9073c4e57b'),
        ('/usr/bin/lz4','81182486af7f01a69c2b704ce974ee843952eaa344fa75503c92e80bd9eed419'),
        ('fixture.py','cf6b926d9d291d1e317ed4d3ab6843a39de1de35a771ffc74359dbcb58ac87c4'),
        ('../probe/diskless.py','8953db37a4bd5b4290de7faefc992a11405c3f228645a763a2af3805c641d0c5'),
    ]:
        pin(name,digest)
    sys.path.append(str(ROOT.parent/'probe'))
    from diskless import archive
    from fixture import table
    from cases import samples
    header, fixtures=samples(table,smoke,binder)
    (tmp/'samples.inc').write_text(header)
    dirs='dev dev/block dev/block/bootdevice dev/block/bootdevice/by-name proc sys system system/bin system/lib64 samples vendor vendor/etc etc'
    rows=[(d,0o40755,b'',0,0) for d in dirs.split()]
    rows.extend([('dev/console',0o20600,b'',5,1),('dev/null',0o20666,b'',1,3),
                 ('dev/urandom',0o20444,b'',1,9),('dev/zero',0o20666,b'',1,5)])
    rows.extend(fixtures)
    fstab=b'/dev/block/bootdevice/by-name/misc /misc emmc defaults defaults\n'
    rows.append(('vendor/etc/fstab.muyu-lab',0o100444,fstab,0,0))
    if binder:
        pin('/usr/include/linux/android/binder.h','9112f4f8c3c4b1216c46d10bb1785408983bc7251db52448fdfbef340dcfbffd')
        pin('/usr/include/linux/android/binderfs.h','d4583ea891b2f1f967e533713896762749c893f8eb08547fbdfbfb6ce2b7cfd6')
        runtime=pin('service.sha256','38141779ade10abb6fca72014c147ba28ede45d648ee04c702bd3f815e39d3fd')
        rows.extend([(d,0o40755,b'',0,0) for d in ('vendor/bin','vendor/bin/hw','labfs')])
    else:
        runtime=pin('runtime.sha256','e0b8928bd315b3cd4c69feda218177f7e07e3243a4444a6c3a319eed530ed444')
    for line in runtime.read_text().splitlines():
        digest,path=line.split()
        require(re.fullmatch(r'(service|runtime)/[a-zA-Z0-9._+@-]+',path),'runtime filename')
        data=pin(path,digest).read_bytes()
        dest=('system/bin/' if path.endswith('/linker64') else 'system/lib64/')+Path(path).name
        if path.endswith('/android.hardware.boot-service.qti'):
            dest='vendor/bin/hw/'+Path(path).name
        rows.append((dest,0o100755,data,0,0))
    flags=['-Wall','-Wextra','-Werror','-O2']
    binary='reader' if binder else 'query'
    libs=['-Lservice','reader.c','-lbinder_ndk'] if binder else ['-Lruntime','query.c','-lboot_control_qti']
    subprocess.run(['/usr/bin/clang-18','--target=aarch64-linux-android35','-fuse-ld=lld-18',
                    '-ffreestanding','-nostdlib','-fpie','-pie',*flags,
                    '-Wl,-dynamic-linker,/system/bin/linker64,-z,now,-z,relro,--no-undefined',
                    *libs,'-lc','-o',tmp/binary],
                   check=True,timeout=25)
    if binder:
        pin(tmp/'reader','7aabc85751329c8f194c4a00ea8927b1e9f316558acbf30d6791cbcb443963ee')
        flags.append('-DTEST_BINDER')
    else:
        pin(tmp/'query','2b3476f4b9900a586e9e406f1255d0e2e9ab49c34505f211184e7d953092679c')
    pin('/usr/bin/g++','9a03d440b5bab3db91104ff5d687f69c1d2035d350689e743bc679d8b2136407')
    pin('/usr/lib/aarch64-linux-gnu/libz.a','a00233b6025386b68adea42faf59d0f077b320e80493826afc32caabb9c4d2ef')
    pin('state.h','dcd180ec6a7680502e126568d5f4e03c96c677c7d5734f206707514269d36912')
    subprocess.run(['/usr/bin/g++','-std=c++20','-O2','-Wall','-Wextra','-Werror',
                    '-fno-rtti','-fno-exceptions','-c','inspect.cc','-o',tmp/'inspect.o'],
                   check=True,timeout=25)
    pin(tmp/'inspect.o','3beeb1a943073f8a20d1ca213f591c9147157c25853e2424ca0bafec745fb889')
    subprocess.run(['/usr/bin/gcc','-std=gnu11',*flags,'-static','-I'+str(tmp),
                    'guest.c',tmp/'inspect.o','-lz','-o',tmp/'guest'],check=True,timeout=25)
    rows.append(('init',0o100755,(tmp/'guest').read_bytes(),0,0))
    rows.append(('system/bin/'+binary,0o100755,(tmp/binary).read_bytes(),0,0))
    require(len(rows)==len({row[0] for row in rows}),'duplicate file')
    (tmp/'initrd').write_bytes(archive(rows))
    for name in (binary,'guest','initrd'):
        data=(tmp/name).read_bytes()
        print(name,len(data),sha256(data).hexdigest(),flush=True)

def main(tag):
    isolated()
    os.environ['PATH']='/usr/bin:/bin'
    require(re.fullmatch(r'(smoke|matrix|one|binder)[0-9]{1,2}',tag),'lab name')
    out=ROOT/(tag+'.log')
    require(not out.exists(),'existing evidence')
    q='/usr/bin/qemu-system-aarch64'
    pin(q,'819ec1020c52a5a951f22d3c9ef5bdddef7c0dd61c589dc0fc8edb2ba311bbb2')
    kernel=pin(STOCK/'gki.raw','276924ebf7ce7594dadb2fea9bae554ec8ebd9447b67d091c99840c0da80ecd1')
    with TemporaryDirectory(dir=ROOT) as directory:
        tmp=Path(directory)
        binder=tag.startswith(('one','binder'))
        build(tmp,tag.startswith(('smoke','one')),binder)
        args=[q,'-no-user-config','-nodefaults','-machine','virt,accel=tcg,gic-version=3,virtualization=on',
              '-cpu','cortex-a710','-smp','2','-net','none','-display','none','-monitor','none',
              '-serial','file:serial','-m','2048','-no-reboot','-kernel',str(kernel),'-initrd','initrd',
              '-append','console=ttyAMA0 earlycon=pl011,0x09000000 loglevel=4 init=/init panic=1 slotclient.memonly=1']
        try:
            subprocess.run(args,cwd=tmp,stdin=subprocess.DEVNULL,check=True,timeout=95)
        finally:
            if (tmp/'serial').is_file():
                data=(tmp/'serial').read_bytes()
                with out.open('xb') as f:
                    f.write(data)
                text=data.decode(errors='replace').replace('\r','')
                print(text[-5500:])
                print(out.name,len(data),sha256(data).hexdigest())
        require('LAB done\n' in text and 'LAB failed' not in text and 'Kernel panic' not in text,
                'incomplete guest run')
        expected=('BINDER prop=_a slots=2 suffix=_a,_b current=0 active=1 success=1,1 merge=0\n'
                  if binder else 'CLIENT suffix=_a,_b current=0 active=1 success=1,1\n')
        require('LAB end ab status=0 ' in text and expected in text,
                'baseline vendor query failed')

if __name__=='__main__':
    main(sys.argv[1])
