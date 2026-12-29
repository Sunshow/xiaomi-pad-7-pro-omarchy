# SPDX-License-Identifier: MIT
"""One controlled QEMU variation, limited to the DMA heap dependency tree."""
from hashlib import sha256
from pathlib import Path
import shutil
import subprocess
import sys
from disk import ROOT, check, read, layout, BLOCK

NAMES = ('debug_symbol gh_arm_drv gh_msgq gh_dbl gh_rm_drv qcom-scm '
         'secure_buffer mem_buf_dev msm_dma_iommu_mapping qcom_dma_heaps').split()


def with_heaps(raw, original):
    read('early_modules.py', 'd6f36a7542a0bab0780860defda6ca006420bda1a6b27d4af11ed0ab5c3758ae')
    from early_modules import module_files
    probe = ROOT.parent / 'probe'
    read(probe/'diskless.py', '8953db37a4bd5b4290de7faefc992a11405c3f228645a763a2af3805c641d0c5')
    sys.path.append(str(probe))
    import diskless
    check(Path(diskless.__file__).resolve()==probe/'diskless.py', 'archive helper')
    check(shutil.which('lz4')=='/usr/bin/lz4', 'lz4 path')
    read('/usr/bin/lz4', '81182486af7f01a69c2b704ce974ee843952eaa344fa75503c92e80bd9eed419')
    fstab = read(probe/'first-stage.fstab', 'c869b5b794f0cd1bb907a2798919a50a1ccb5b5e31e112b486ae548ee4c8c15f')
    base = [('first_stage_ramdisk', 0o40755, b'', 0, 0),
            ('first_stage_ramdisk/fstab.qcom', 0o100644, fstab, 0, 0)]
    check(diskless.archive(base)==original[:3772], 'unexpected starting prefix')
    row, = (r for r in layout(True)[0] if r[0]=='vendor_boot_a')
    with raw.open('rb') as f:
        f.seek((row[1]+1)*BLOCK)
        packed=f.read(20026575)
    flat=subprocess.run(['/usr/bin/lz4','-dcq'], input=packed, capture_output=True,
                        check=True, timeout=10).stdout
    check(sha256(flat).hexdigest()=='fab50ad846763e05ba8dd9c495eb97e28d8c9c835f137a98bb3f337115a31e4e',
          'pinned factory archive')
    files=module_files(flat)
    modules = [name+'.ko' for name in NAMES]
    paths = {'/lib/modules/'+k for k in modules}
    deps = {}
    for line in files['modules.dep'].decode().splitlines():
        k,sep,rest=line.partition(':')
        if k in paths:
            check(sep and k not in deps and set(rest.split())<=paths, 'dependency outside subset')
            deps[k]=line
    root='/lib/modules/qcom_dma_heaps.ko'
    check(set(deps)==paths and set(deps[root].split()[1:])==paths-{root}, 'heap dependency set')
    load=[k for k in files['modules.load'].decode().splitlines() if k in modules]
    check(sorted(load)==sorted(modules), 'factory module order')
    entries={k:files[k] for k in modules+['modules.blocklist','modules.softdep','modules.alias']}
    entries['modules.dep']=('\n'.join(deps.values())+'\n').encode()
    entries['modules.load']=('\n'.join(load)+'\n').encode()
    base += [(d, 0o40755, b'', 0, 0) for d in ('lib','lib/modules')]
    base += [('lib/modules/'+k,0o100644,v,0,0) for k,v in entries.items()]
    prefix=diskless.archive(base)
    result=prefix+original[3772:]
    check(result[len(prefix):]==original[3772:] and
          sha256(result[len(prefix):len(prefix)+2307770]).hexdigest()==
          '8573afb012d0728785d2ef8db32fe705a58e4cf5d4473473aed878c4e71c3341', 'generic changed')
    print('QEMU only, factory subset',len(modules),'prefix',len(prefix),sha256(prefix).hexdigest())
    return result
