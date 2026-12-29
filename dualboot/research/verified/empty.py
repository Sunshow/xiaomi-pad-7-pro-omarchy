# SPDX-License-Identifier: MIT
"""A newly created, empty F2FS fixture. Never use a tablet metadata dump."""
from pathlib import Path
import sys
from hashlib import sha256
sys.path.insert(0, str(Path(__file__).resolve().parent))
from disk import ROOT, layout, BLOCK, check

def populate_empty(raw):
    target,=[row for row in layout(True)[0] if row[0]=='metadata']
    p=ROOT/'blank.f2fs'
    check(raw.parent.parent==ROOT and raw.name=='guest.raw' and raw.is_file()
          and not raw.is_symlink() and not raw.parent.is_symlink(),'temporary disk only')
    check(target==('metadata',85504,101887,0) and p.is_file() and not p.is_symlink()
          and p.stat().st_size==64<<20,'scratch filesystem')
    b=p.read_bytes()
    check(sha256(b).hexdigest()=='97d05326cc940ec635be3f4fb065b45bb39150210aa10e01bde4ad0b2bc45133'
          and b[1024:1028]==b[5120:5124]==bytes.fromhex('1020f5f2'),'fixture')
    start=target[1]*BLOCK
    with raw.open('r+b') as f:
        f.seek(start)
        check(f.read(len(b))==bytes(len(b)),'destination not blank')
        f.seek(start)
        check(f.write(b)==len(b) and f.tell()==(target[2]+1)*BLOCK,'extent')
        f.seek(start)
        check(f.read(len(b))==b,'readback')
    print('PASS empty synthetic F2FS in disposable guest')
