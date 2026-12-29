# SPDX-License-Identifier: MIT
"""Construct an isolated, synthetic Android misc and a QEMU platform bus.

No path or sector parameters. Both GPTs originate in the virt fixture.
No tablet partition table, boot request, identifiers, or storage are used.
"""
from hashlib import sha256
from pathlib import Path
import struct
import subprocess
import sys
import zlib

sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'firststage'))
from volumes import BLOCK, check, layout, table

ROWS, LAST = layout(True)
FIRST = LAST + 1 - 256
LEN = 128
STATUS = struct.pack('<BIBB', 2, 0x56740ab0, 0, 0)


def sample():
    primary, backup = table(True)
    check(len(primary)==6*BLOCK and len(backup)==5*BLOCK and
          primary[2*BLOCK:]==backup[:-BLOCK] and len(ROWS)==16 and
          ROWS[-1][2]+1==FIRST and FIRST+LEN<=LAST-4, 'virtual tail space')
    entries = bytearray(primary[2*BLOCK:])
    check(not any(entries[16*128:]), 'allocated slot')
    struct.pack_into('<16s16sQQQ72s', entries, 16*128, b'FAKE_TEST_TYPE',
                     b'\x11'*16, FIRST, FIRST+LEN-1, 0, 'misc'.encode('utf-16le'))

    def header(original):
        h=bytearray(original)
        check(len(h)==BLOCK and h[:8]==b'EFI PART' and
              struct.unpack_from('<I',h,12)[0]==92, 'virtual header')
        struct.pack_into('<I',h,88,zlib.crc32(entries))
        struct.pack_into('<I',h,16,0)
        struct.pack_into('<I',h,16,zlib.crc32(h[:92]))
        return h
    new_primary=primary[:BLOCK]+header(primary[BLOCK:2*BLOCK])+entries
    new_backup=entries+header(backup[-BLOCK:])
    content=bytearray(LEN*BLOCK)
    content[32768:32768+len(STATUS)]=STATUS  # synthetic Virtual A/B v2, no update
    return new_primary,new_backup,bytes(content)


def install(raw):
    from disk import ROOT
    check(raw.parent.parent==ROOT and not raw.parent.is_symlink() and
          not raw.is_symlink() and raw.is_file() and raw.name=='guest.raw' and
          raw.stat().st_size==(LAST+1)*BLOCK,'private virtual disk')
    old=table(True)
    start,end,payload=sample()
    spans=[(0,old[0],start),((LAST-4)*BLOCK,old[1],end),
           (FIRST*BLOCK,bytes(LEN*BLOCK),payload)]
    with raw.open('r+b') as f:
        for i in (1,2):
            for offset,before,after in spans:
                f.seek(offset)
                check(len(before)==len(after) and f.read(len(before))==(before if i==1 else after),
                      'fixture did not match')
            if i==1:
                for offset,before,after in spans:
                    f.seek(offset)
                    check(f.write(after)==len(after),'short synthetic write')
    print('QEMU test only, two synthetic headers and empty misc with NONE',FIRST,LEN)


def bridge(out,args):
    from disk import ROOT,read
    check(out.parent==ROOT and not out.is_symlink() and
          args[0]=='/usr/bin/qemu-system-aarch64','private guest')
    dtc='/usr/bin/dtc'
    read(dtc,'4f744b47eb388b472d449b4366678aa96ea3ee40d2747280aa6570d9572aec9c')
    before=out/'stock.dtb'
    after=out/'soc.dtb'
    check(not before.exists() and not after.exists(), 'new directory')
    demo=args[:args.index('-kernel')]
    demo[demo.index('-machine')+1]+=',dumpdtb=stock.dtb'
    # No drive or serial file in the DT-only process.
    demo[demo.index('-serial')+1]='none'
    subprocess.run(demo,cwd=out,check=True,timeout=10,stdin=subprocess.DEVNULL)
    def dt(data,kind,target):
        return subprocess.run([dtc,'-q','-I',kind,'-O',target],input=data,cwd=out,
                              check=True,capture_output=True,timeout=10).stdout
    src=dt(before.read_bytes(),'dtb','dts')
    node=b'\n\tpcie@10000000 {'
    check(src.count(node)==1 and b'\n\tsoc {' not in src,'host bridge location')
    begin=src.index(node)
    stop=src.index(b'\n\t};',begin)+4
    pci=src[begin:stop]
    check(b'compatible = "pci-host-ecam-generic";' in pci and
          b'reg = <0x40 0x10000000 0x00 0x10000000>;' in pci, 'virt PCI address')
    # A transparent simple-bus makes the platform device a child of soc.
    parent=(b'\n\tsoc {\n\t\tcompatible = "simple-bus";\n\t\t#address-cells = <2>;\n'
            b'\t\t#size-cells = <2>;\n\t\tranges;\n')
    tree=dt(src[:begin]+parent+pci+b'\n\t};'+src[stop:],'dts','dtb')
    check(b'\n\t\tpcie@10000000 {' in dt(tree,'dtb','dts'),'moved host bridge')
    with after.open('xb') as f:f.write(tree)
    print('QEMU transparent SoC bus, unchanged PCI ranges')
    return ['-dtb','soc.dtb']


if __name__=='__main__':
    for part in sample():
        print(len(part),sha256(part).hexdigest())
