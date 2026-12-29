# SPDX-License-Identifier: MIT
"""Associate observed virtual disk reads with pinned vendor EROFS extents.

An intersection alone does not prove execution. No guest data drives a
physical read. The range for each component comes from dump.erofs.
"""
from pathlib import Path
import sys
from collections import Counter
sys.path.insert(0,str(Path(__file__).resolve().parent))
from requests import READ, layout, check
from content import manifest, BLOCK

PROGRAMS = {
    'audio':(26419200,26423296),
    'boot_hal':(900681728,900698112),
    'boot_lib':(687558656,687661056),
    'recovery_lib':(826056704,826130432)
}

def hits(d, trace):
    table=manifest((d/'../../m42/stock/coverage.json').read_bytes())
    vendor=table['vendor']
    (origin,_),=vendor['extents']
    super_start=layout(True)[0][-1][1]
    start=super_start+origin//BLOCK
    data=set()
    for line in trace:
        row=READ.fullmatch(line)
        if not row:continue
        n,x=int(row[2]),int(row[4],16)-start
        check(0<n<16384 and int(row[3])==n*BLOCK, 'read length')
        if 0<=x<vendor['length']//BLOCK:
            data.update(range(x,x+n))
    check(all(0<=a<b<=vendor['length'] and a%BLOCK==b%BLOCK==0
              for a,b in PROGRAMS.values()),'vendor offsets')
    return {key:len(data.intersection(range(a//BLOCK,b//BLOCK)))
            for key,(a,b) in PROGRAMS.items()}

if __name__=='__main__':
    for arg in sys.argv[1:]:
        p=Path(arg)
        trace=p.read_text().splitlines()
        counts=Counter(t.split(' ')[0] for t in trace)
        print(p.name, 'controller',dict(counts),'coverage',hits(p.parent,trace))
