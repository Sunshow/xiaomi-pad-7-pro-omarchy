# SPDX-License-Identifier: MIT
"""Report absent pages from the private simulation, never query a live device."""
from pathlib import Path
import sys
import re
from collections import Counter
sys.path.insert(0,str(Path(__file__).resolve().parent))
from requests import READ, layout, check
from content import manifest, BLOCK
from blocks import index, selected
from catalog import catalog
from rules import rules
from support import support
from apex import apex
from drivers import drivers
from tools_pages import tools_pages
from extra_rc import extra_rc
from post_pages import post_pages
import samples
samples.BLOCK=BLOCK
samples.verify=check

RUNS={'traced':(), 'services':(), 'vendor':('vendor',), 'further':('vendor','system_ext'),
      **dict.fromkeys(('clean','runtime','heaps','cliffs','bus'),('vendor','system_ext'))}

def analyze(d,run):
    volumes=manifest((d/'../../m42/stock/coverage.json').read_bytes())
    supplied={'system',*RUNS[run]}
    start=layout(True)[0][-1][1]
    known_pages={}
    bounds=[]
    for name,e in volumes.items():
        pos=0
        for base,size in e['extents']:
            bounds.append((start+base//BLOCK,start+(base+size)//BLOCK,pos,name))
            pos+=size//BLOCK
        if name in supplied:
            continue
        known=set(samples.positions(e))
        for fn in (selected,catalog,rules,support,apex,drivers,tools_pages,extra_rc):
            if fn(e,name):
                known.update(i for _,i in index({name:e},fn))
        if run in ('runtime','heaps','cliffs','bus') and post_pages(e,name):
            known.update(i for _,i in index({name:e},post_pages))
        known_pages[name]=known
    holes={}
    totals=Counter()
    for line in (d/(run+'.trace')).read_text().splitlines():
        m=READ.fullmatch(line)
        if not m:continue
        first,n=int(m[4],16),int(m[2])
        check(0<n<16384 and int(m[3])==n*BLOCK,'width')
        for lo,hi,pos,name in bounds:
            a=max(first,lo)
            end=min(hi,first+n)
            if a>=end:continue
            totals[name]+=end-a
            if name in supplied:continue
            e=volumes[name]
            for page in range(pos+a-lo,pos+end-lo):
                if page in known_pages[name]:continue
                key='data' if page<e['length']//BLOCK else (
                    'tree' if page<(e['length']+e['tree'])//BLOCK else 'trailer')
                holes.setdefault((name,key),set()).add(page)
    print(run,'read blocks (including re-reads)',dict(totals))
    for k,v in sorted(holes.items()):print('absent in fixture',k,len(v),'examples',sorted(v)[:8])
    errors=re.findall(r'device-mapper: verity: 254:(\d+): (metadata|data) block (\d+) is corrupted',
                      (d/(run+'.serial')).read_text())
    mapped={int(n):name for name,n in re.findall(r'Created logical partition (\w+)_a on device /dev/block/dm-(\d+)',
                                                  (d/(run+'.serial')).read_text())}
    for dev,kind,addr in errors:
        k=(mapped[int(dev)],'tree' if kind=='metadata' else 'data')
        check(int(addr) in holes.get(k,set()),'corruption not explained by sparse coverage')
        print('PASS exact missing block',*k,addr)
    return holes

if __name__=='__main__':
    for run in sys.argv[2:]:analyze(Path(sys.argv[1]),run)
