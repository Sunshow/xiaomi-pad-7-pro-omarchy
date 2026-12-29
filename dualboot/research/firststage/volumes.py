# SPDX-License-Identifier: MIT
"""Disposable NVMe model for a QEMU guest. Synthetic GPT with optional unmodified boot backups, empty metadata, no system contents."""
import struct
import zlib
from hashlib import sha256
from pathlib import Path

def check(condition, reason):
    if not condition:
        raise ValueError(reason)

def read(p, digest):
    p = Path(p)
    check(p.is_file() and not p.is_symlink() and p.stat().st_size <= 40 << 20, p)
    data = p.read_bytes()
    check(sha256(data).hexdigest() == digest, p)
    return data

def isolated():
    here = Path.cwd()
    check(here.name == "factory" and here.parent.name.startswith("bundle-m42.")
          and Path("/tmp") in here.parents and Path("/.dockerenv").is_file(), "isolated guest only")

BLOCK = 4096
COUNT = 128
NAMES = ("boot", "dtbo", "init_boot", "recovery", "vbmeta", "vbmeta_system", "vendor_boot")
SUPER = 11274289152

def layout(full=False):
    names = [name+"_"+side for side in "ab" for name in NAMES]
    original = {"boot_a":96, "dtbo_a":24, "init_boot_a":8, "vendor_boot_a":96, "recovery_a":100}
    widths = [(s, (original.get(s,1) if full else 1) << 20) for s in names] + [("metadata", 64 << 20), ("super", SUPER)]
    cursor = 256
    rows = []
    for i, (name, width) in enumerate(widths):
        attr = {"boot_a":0x72, "boot_b":0x67}.get(name,0)
        rows.append((name, cursor, cursor+width//BLOCK-1, attr))
        cursor += width//BLOCK
    return rows, cursor+255

def table(full=False):
    rows, last = layout(full)
    mbr = bytearray(BLOCK)
    struct.pack_into("<B3xII",mbr,450,0xee,1,last)
    mbr[510:512] = b"\x55\xaa"
    entries = bytearray(COUNT*128)
    for i,(name,start,end,attr) in enumerate(rows):
        struct.pack_into("<16s16sQQQ72s",entries,i*128,b"FAKE_TEST_TYPE",bytes([i+1])*16,
                         start,end,attr<<48,name.encode("utf-16le"))
    def head(pos,other,first):
        b = bytearray(BLOCK)
        struct.pack_into("<8sIIIIQQQQ16sQIII",b,0,b"EFI PART",65536,92,0,0,pos,other,
                         6,last-5,b"SYNTHETIC_TEST",first,COUNT,128,zlib.crc32(entries))
        struct.pack_into("<I",b,16,zlib.crc32(b[:92]))
        return b
    return mbr+head(1,last,2)+entries,entries+head(last,1,last-4)

def originals():
    for name, pin in (("vbmeta_a","6824f6704280a4a37376067a605d05791467f7272c5cc308062d6ce3067d5e77"),
                      ("vbmeta_system_a","f67a3ad2c2d5f09e23ed4a453647d1ffd04241efda17753449530c6409983ad9")):
        buf=read("verified/"+name+".img",pin)
        check(len(buf)==131072 and buf[:4]==b"AVB0" and buf[120:124]==bytes(4),name)
        yield name,buf

def factory_images():
    # Ordinary, unchanged, manufacturer images. No host device files.
    for name,pin in (
        ("boot_a","b25b2e9917a13b7eec38025e24963d858e222f16faee676e284bf0d57ca56976"),
        ("recovery_a","943f797e7a7d2063bf0bc103195e391283d84cc402c4785626c532dd0acf03ea"),
        ("init_boot_a","36013d30ee63f765d06903e29beadb8d3c440fed6d649bdc4c84f529c39731a4"),
        ("vendor_boot_a","d5ea9cc44cf037bbf436a76260732d2dc47f48d37c6e1dd20f1e17ed571e97d8"),
        ("dtbo_a","13318c09ac93d9596a9b6a7d45c0288b2d8b630a56676b19c89ebf32c27dcb6a")):
        p=Path("verified")/(name+".img")
        check(p.is_file() and not p.is_symlink() and p.stat().st_size<=100<<20,name)
        buf=p.read_bytes()
        check(sha256(buf).hexdigest()==pin,name)
        yield name,buf

def create(out, profile):
    isolated()
    check(profile in ("empty","labels","both","a-only","b-only","stock-a","chain"),"profile")
    rows, last = layout(profile=="chain")
    first, end = table(profile=="chain")
    n = (last+1)*BLOCK
    start = rows[-1][1]*BLOCK
    check(start+SUPER == n-256*BLOCK, "super length")
    lp = bytearray(read("../probe/lp.bin","615d12f0942455a9ac491085c7172edf79775484fc4719d3d35c400821e039be"))
    check(len(lp)==401408 and lp[:4096]==lp[4096:8192] and lp[8192:204800]==lp[204800:], "LP copies")
    if profile in ("a-only","b-only"):
        # Omit both copies of the other slot from the synthetic sample.
        for group in range(2):
            off=8192+(group*3+int(profile=="a-only"))*65536
            lp[off:off+65536]=bytes(65536)
    if profile in ("empty","labels"):
        lp=bytes(len(lp))
    check(out.parent.parent == Path.cwd() and out.name == "guest.raw" and
          not out.parent.is_symlink() and not out.is_symlink(), "new guest image only")
    with out.open("xb") as f:
        f.truncate(n)
        if profile!="empty":
            f.seek(0); f.write(first)
            f.seek(n-len(end)); f.write(end)
            f.seek(start+BLOCK); f.write(lp)
            if profile=="chain":
                for name,buf in factory_images():
                    (_,pos,stop,_), = [row for row in rows if row[0]==name]
                    check(len(buf)==(stop-pos+1)*BLOCK,"factory size")
                    f.seek(pos*BLOCK)
                    f.write(buf)
            if profile in ("stock-a","chain"):
                for name,buf in originals():
                    (_,pos,stop,_), = [row for row in rows if row[0]==name]
                    check(len(buf) <= (stop-pos+1)*BLOCK, "size")
                    f.seek(pos*BLOCK)
                    f.write(buf)
    return n, sha256(first+lp+end).hexdigest() if profile!="empty" else "blank"
