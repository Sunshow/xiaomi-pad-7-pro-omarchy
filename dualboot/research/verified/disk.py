# SPDX-License-Identifier: MIT
"""Fixed sparse Android Verified Boot fixture, for the isolated virt lab only."""
import hashlib
import os
from pathlib import Path
import struct
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
if (ROOT != Path.cwd() or ROOT.name != 'verified' or
    not ROOT.parent.name.startswith("bundle-m43.") or Path("/tmp") not in ROOT.parents or
    not Path("/.dockerenv").is_file() or len(Path("/proc/net/route").read_text().splitlines()) != 1 or
    any(int(p.read_text(), 0) & 1 for p in Path("/sys/class/net").glob("*/flags") if p.parent.name!="lo") or
    any(Path("/dev").glob("sd*")) or any(Path("/dev").glob("nvme*"))):
    raise SystemExit("isolated laboratory only")
sys.path.insert(0, str(ROOT))
from volumes import BLOCK, SUPER, check, factory_images, originals, read, table, layout
from content import manifest
from samples import offsets, checked_pages
import samples
samples.hashlib = hashlib
samples.BLOCK = BLOCK
samples.verify = check

def disk(out):
    read("volumes.py", "ce8ec63fb6b32d6e1881bc8bbd074a5891f807bdf385773e71d32c1b7689f48e")
    check(out.parent.parent == ROOT and out.name == 'guest.raw' and
          not out.parent.is_symlink() and not out.is_symlink(), 'isolated image')
    rows, last = layout(True)
    start, end = table(True)
    super_at = rows[-1][1] * BLOCK
    check(rows[-1][0] == 'super' and super_at + SUPER == (last+1-256)*BLOCK, 'capacity')
    lp = read("../probe/lp.bin", "615d12f0942455a9ac491085c7172edf79775484fc4719d3d35c400821e039be")
    vol = manifest(Path("coverage.json").read_bytes())
    data = checked_pages(vol, read("full.bin","65ca068cc29bbfb6403c328a827fe19eb4079539e9d868bb4b2c970484eaae80"))
    with out.open("xb") as f:
        f.truncate((last+1)*BLOCK)
        f.write(start)
        f.seek((last+1)*BLOCK-len(end))
        f.write(end)
        f.seek(super_at+BLOCK)
        f.write(lp)
        for group in (originals(), factory_images()):
            for name, blob in group:
                (_, pos, stop, _), = [row for row in rows if row[0] == name]
                check(len(blob) <= (stop+1-pos)*BLOCK, 'image size')
                f.seek(pos*BLOCK)
                f.write(blob)
        for k in range(0, len(data), BLOCK+8):
            offset, page = struct.unpack_from("<Q4096s",data,k)
            check(1<<20 <= offset <= SUPER-BLOCK, 'system page')
            f.seek(super_at+offset)
            f.write(page)
    print('virtual disk, 7 origins, 8 tree roots, sample pages', len(data)//(BLOCK+8),flush=True)
    return super_at

def run_avb(out, profile='stock', expect='OK', tool='./verify'):
    check(profile in {'stock','future','untrusted'} and tool in ('./verify','./verify-san','./verify-bus'), 'profile')
    with out.open('rb') as f:
        r = subprocess.run([tool,profile], stdin=f, capture_output=True, timeout=30)
    lines=r.stderr.decode().splitlines()
    if r.returncode != int(expect!='OK') or 'AVB '+expect not in lines:
        print(*lines[-10:],sep='\n')
        raise RuntimeError('unexpected AVB result')
    if expect != 'OK':
        check(r.stdout==b'', 'no handoff on error')
        print('PASS rejection', profile, expect)
        return
    check(lines[-1]=='verified metadata=4 payloads=5 floors=4 bytes=12928', 'incomplete verification')
    result = r.stdout.strip().split()
    print('PASS',lines[-1], 'arguments:',[entry.partition(b"=")[0].decode() for entry in result])
    return result
