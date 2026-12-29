# SPDX-License-Identifier: MIT
"""Hand off libavb output only inside a disposable QEMU virt boot.

No userdata disk, passthrough, interactive or export options. The guest
kernel and generic initrd must match the verified boot and init_boot bytes.
"""
import os
from pathlib import Path
import re
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory
from hashlib import sha256

sys.path.insert(0, str(Path(__file__).resolve().parent))
from disk import ROOT, check, read, run_avb, disk, layout, BLOCK

def inputs(raw, options, *, cliffs=False, bus=False):
    # This guest is allowed only the complete signed release known to the lab.
    v = {}
    for token in options:
        k, sep, val = token.partition(b'=')
        check(sep and k not in v and val and b'\0' not in token, 'ambiguous option')
        v[k] = val
    required = {b'androidboot.vbmeta.'+key for key in (
        b'device', b'avb_version', b'device_state', b'hash_alg', b'size', b'digest')}
    check(v.keys() == required | {b'androidboot.veritymode'}, 'AVB option set')
    check(v[b'androidboot.veritymode'] == b'enforcing' and
          v[b'androidboot.vbmeta.device_state'] == b'unlocked' and
          v[b'androidboot.vbmeta.size'] == b'12928' and
          v[b'androidboot.vbmeta.hash_alg'] == b'sha256' and
          re.fullmatch(b'[0-9a-f]{64}', v[b'androidboot.vbmeta.digest']), 'unexpected AVB profile')
    kernel = read('gki.raw','276924ebf7ce7594dadb2fea9bae554ec8ebd9447b67d091c99840c0da80ecd1')
    rd = read('a-virt','b62112ca4395b88d916d3c81622e4f84329977e8d6cd428fc194c765378390d5')
    config = rd[-885:-20]
    def trailer(b):
        return struct.pack('<II',len(b),sum(b)) + b'#BOOTCONFIG\n'
    check(rd[-20:]==trailer(config), 'fixture trailer')
    with raw.open('rb') as f:
        for name, data in [('boot_a',kernel), ('init_boot_a',rd[3772:3772+2307770])]:
            row, = (x for x in layout(True)[0] if x[0]==name)
            f.seek((row[1]+1)*BLOCK)
            check(f.read(len(data))==data, 'different boot payload')
    # Keep stock first-stage mount rules. Match the QEMU host bridge, not UFS.
    config = config.split(b'androidboot.fixture0=',1)[0]
    check(config.count(b'androidboot.slot_suffix=_a\n')==1 and b'vbmeta' not in config
          and b'veritymode' not in config,'unexpected source')
    config = config.replace(b'boot_devices=soc/1d84000.ufshc\n',b'boot_devices=4010000000.pcie\n')
    check(config.count(b'boot_devices=4010000000.pcie\n')==1,'virtual PCI')
    if cliffs:
        # Simulated board input only. virt has no Qualcomm soc0/soc_id for
        # the QCV script to map to a VINTF file. Never synthesize HAL results.
        check(b'product.vendor.sku' not in config,'ambiguous test SKU')
        config += b'androidboot.product.vendor.sku=cliffs\n'
    if bus:
        check(cliffs and config.count(b'bootdevice=1d84000.ufshc\n')==1, 'virtual platform')
        config=config.replace(b'bootdevice=1d84000.ufshc\n', b'bootdevice=4010000000.pcie\n')
        config=config.replace(b'boot_devices=4010000000.pcie\n', b'boot_devices=soc/4010000000.pcie\n')
    config += b'\n'.join(options) + b'\n'
    return rd[:-885] + config + trailer(config)

def boot(raw,options,*,storage=False,profile=None):
    out = raw.parent
    exe = '/usr/bin/qemu-system-aarch64'
    read(exe,'819ec1020c52a5a951f22d3c9ef5bdddef7c0dd61c589dc0fc8edb2ba311bbb2')
    check(profile in (None,'heaps','cliffs','factory','bus'), 'known virtual profile')
    payload=inputs(raw,options,cliffs=profile in ('cliffs','factory','bus'),bus=profile=='bus')
    if profile in ('heaps','cliffs','bus'):
        from ramdisk import with_heaps
        payload=with_heaps(raw,payload)
    elif profile=='factory':
        # The entire unchanged vendor archive, including the normal load list.
        row, = (r for r in layout(True)[0] if r[0]=='vendor_boot_a')
        with raw.open('rb') as f:
            f.seek((row[1]+1)*BLOCK)
            prefix=f.read(20026575)
        check(sha256(prefix).hexdigest()=='bbe5348f436246934782a0c4c7d8b280572277b73bba4e5127cc7f32d3d30c4d',
              'stock vendor archive')
        payload=prefix+payload[3772:]
        check(sha256(payload[20026575:20026575+2307770]).hexdigest()==
              '8573afb012d0728785d2ef8db32fe705a58e4cf5d4473473aed878c4e71c3341','generic archive')
        print('QEMU only, complete stock vendor and generic archives, virtual cliffs SKU')
    with (out/'initrd').open('xb') as f:
        f.write(payload)
    args=[exe,'-no-user-config','-nodefaults','-machine','virt,accel=tcg,gic-version=3,virtualization=on',
          '-cpu','cortex-a710','-smp','2','-net','none','-display','none','-monitor','none',
          '-serial','file:serial','-m','2048','-no-reboot','-kernel',str(ROOT/'gki.raw'),'-initrd','initrd',
          '-append','console=ttyAMA0 earlycon=pl011,0x09000000 loglevel=7 ignore_loglevel printk.devkmsg=on init=/init bootconfig panic=1',
          '-drive','file=guest.raw,format=raw,if=none,id=sim,snapshot=on',
          '-device','nvme,drive=sim,serial=synthetic,addr=0x1,logical_block_size=4096,physical_block_size=4096']
    # Snapshot I/O observed at the virtual controller. Includes requests
    # even when a later layer rejects them or the snapshot is discarded.
    with (out/'events').open('x') as f:
        for event in ('io_cmd','read','write','dsm','dsm_deallocate','copy','flush_ns','format_set'):
            print('pci_nvme_'+event,file=f)
    args+=['-trace','events=events,file=nvme.log']
    if profile=='bus':
        from virtual_bus import bridge
        args+=bridge(out,args)
    limit = 390 if profile in ('cliffs','factory','bus') else (330 if storage else 150)
    subprocess.run(args,check=True,timeout=limit,cwd=out,stdin=subprocess.DEVNULL)
    return (out/'serial').read_bytes()

if __name__=='__main__':
    os.umask(0o077)
    with TemporaryDirectory(dir=ROOT) as tmp:
        raw=Path(tmp)/'guest.raw'
        disk(raw)
        log=boot(raw,run_avb(raw))
        with Path('boot.log').open('xb') as dest:
            dest.write(log)
        print('serial',len(log),sha256(log).hexdigest())
