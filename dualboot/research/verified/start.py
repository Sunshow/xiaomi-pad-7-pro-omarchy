# SPDX-License-Identifier: MIT
"""Replay the first-stage probe with authenticated additional EROFS pages."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import os

sys.path.insert(0,str(Path(__file__).resolve().parent))
from guest import boot
from disk import ROOT, disk, check, manifest, read, run_avb
from blocks import decode

def add(raw,base,table):
    pages=decode(table,read('extra.bin','10a85f135de95c632b770a5b30c46c985428d826be7076986abdb98aa107e82f'))
    with raw.open('r+b') as out:
        for offset,page in sorted(pages.items()):
            out.seek(base+offset)
            prev=out.read(4096)
            check(prev==page or not any(prev),'overlap')
            out.seek(-4096,1)
            out.write(page)
    print('PASS verified index pages',len(pages),flush=True)

def start():
    os.umask(0o077)
    table=manifest(Path('coverage.json').read_bytes())
    with TemporaryDirectory(dir=ROOT) as tmp:
        raw=Path(tmp)/'guest.raw'
        base=disk(raw)
        add(raw,base,table)
        serial=boot(raw,run_avb(raw))
        for name,data in [('serial',serial),('trace',(raw.parent/'nvme.log').read_bytes())]:
            with Path('branch.'+name).open('xb') as f:
                f.write(data)

if __name__=='__main__':
    start()
