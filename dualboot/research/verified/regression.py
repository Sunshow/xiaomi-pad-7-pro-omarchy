# SPDX-License-Identifier: MIT
"""Regular file tests in a new scratch directory. No system is started."""
from pathlib import Path
import sys
import os
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parent))
from disk import ROOT, layout, disk, check, read, run_avb, BLOCK, manifest
from guest import inputs
from blocks import decode

def exercise():
    os.umask(0o077)
    with TemporaryDirectory(dir=ROOT) as tmp:
        raw=Path(tmp)/'guest.raw'
        disk(raw)
        pos={name:sector*BLOCK for name,sector,_,_ in layout(True)[0]}
        path='init_boot_a_kernelsu_current.img'
        installed=read(path,'0eef2dd40920c6a1f136639c8886ee35c026845184d4c94dc8208a27a5769b8b')
        original=read('init_boot_b.img','36013d30ee63f765d06903e29beadb8d3c440fed6d649bdc4c84f529c39731a4')
        check(len(installed)==len(original)==8<<20,'partition size')
        for exe in ('./verify','./verify-san'):
            before=run_avb(raw,tool=exe)
            inputs(raw,before)
            run_avb(raw,'untrusted','ERROR_PUBLIC_KEY_REJECTED',exe)
            run_avb(raw,'future','ERROR_ROLLBACK_INDEX',exe)
            for name in ('boot','recovery','vendor_boot','init_boot','dtbo','vbmeta','vbmeta_system'):
                field=pos[name+'_a']+(300 if name.startswith('vbmeta') else 8192)
                with raw.open('r+b',buffering=0) as f:
                    orig=os.pread(f.fileno(),1,field)
                    check(len(orig)==1,'inside sample')
                    os.pwrite(f.fileno(),bytes([orig[0]^1]),field)
                    run_avb(raw,'stock','ERROR_VERIFICATION',exe)
                    os.pwrite(f.fileno(),orig,field)
                print('PASS rejected damaged virtual',name)
            # Compare previously captured init_boot contents. Neither is executed.
            with raw.open('r+b',buffering=0) as f:
                f.seek(pos['init_boot_a'])
                f.write(installed)
                run_avb(raw,'stock','ERROR_VERIFICATION',exe)
                print('PASS installed modified copy not accepted by strict original descriptor')
                f.seek(pos['init_boot_a'])
                f.write(original)
            check(run_avb(raw,tool=exe)==before,'signed stock restore')
            print('PASS unmodified duplicate is byte-identical',exe)
        table=manifest(Path('coverage.json').read_bytes())
        data=read('extra.bin','10a85f135de95c632b770a5b30c46c985428d826be7076986abdb98aa107e82f')
        decode(table,data)
        for p in (0,len(data)//2,len(data)-1):
            damaged=bytearray(data)
            damaged[p]^=1
            try:
                decode(table,damaged)
            except ValueError as err:
                check('branch mismatch' in str(err),'unexpected rejection')
            else:
                raise AssertionError('incorrectly trusted page')
        print('PASS three modified page sets rejected')

if __name__=='__main__':
    exercise()
