# SPDX-License-Identifier: MIT
"""Add the authenticated system filesystem in a disconnected QEMU guest."""
from pathlib import Path
import sys, os
from tempfile import TemporaryDirectory
from hashlib import sha256
sys.path.insert(0, str(Path(__file__).resolve().parent))
from start import add
from disk import ROOT, BLOCK, disk, manifest, check, run_avb
from guest import boot
from system_volume import validate_system, SIGNED, SIZE, START, META, TAIL

def populate(raw, base):
    src=ROOT/'signed-system.bin'
    validate_system(src,Path('coverage.json').read_bytes())
    h=sha256()
    with src.open('rb') as source, raw.open('r+b') as dest:
        for pos,n in ((0,SIGNED),(SIZE-TAIL,TAIL),(META,BLOCK)):
            dest.seek(base+START+pos)
            while n:
                b=source.read(min(n,1<<20))
                check(b,'short system file')
                h.update(b)
                dest.write(b)
                n-=len(b)
    check(h.hexdigest()=='2178b91fbae3d33ce0dce943ba710c95795d75b460fe674b78fe4af5bb711486','untrusted fixture')

def run():
    os.umask(0o077)
    table=manifest((ROOT/'coverage.json').read_bytes())
    with TemporaryDirectory(dir=ROOT) as tmp:
        raw=Path(tmp)/'guest.raw'
        base=disk(raw)
        add(raw,base,table)
        populate(raw,base)
        try:
            serial=boot(raw,run_avb(raw))
        finally:
            for old,new in [('serial','system.serial'),('nvme.log','system.trace')]:
                if (raw.parent/old).exists():
                    with Path(new).open('xb') as f:
                        f.write((raw.parent/old).read_bytes())

if __name__=='__main__':
    run()
