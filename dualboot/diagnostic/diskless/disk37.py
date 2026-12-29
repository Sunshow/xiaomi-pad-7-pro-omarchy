# SPDX-License-Identifier: MIT
"""Create only local RAM images. Lab and board have distinct pinned payloads."""
import os, struct, sys, tempfile, tomllib
from pathlib import Path
from hashlib import sha256
sys.path.insert(0,str(Path.cwd()))
from pack import DISK_SIZE, make_disk, verify_disk, require, PAGE, MB
from pack_m21 import checked, board_table, N, FAT, DTB, SIZE, EMPTY, OFFSET, FD
from pack36 import TRIAL as PARENT, REPORT as PREVIOUS

TARGETS={
    "tablet":(55552512,"2fa7157b2d6412f3c4d5cba6299c8be30ffd9efca5dd9d37dbd7a4f56d7e5c6c"),
    "machine":(55538688,"a669b512a365dcfa5809402b580d5c816ae9d9e791f300f6049596bea058f754")}
TRIAL="c320ceaae3ffd6885c25d7acadb0de9a0556a35a9625ff37332807ef28ccd46d"
TABLET="4881fddac98685d1c0834c5b3856d52c3fcc0aba1437161ce5f558af61944598"
MACHINE="0580d8851fd428473b5e8e13e85fa41522be26ec5bbc68e55aa9e5d503f699b1"
REPORT=OFFSET+0x34fa600

def fixed(name,pin):
    p=Path(name)
    require(not p.is_symlink() and sha256(p.read_bytes()).hexdigest()==pin,name)
    return p.read_bytes()


def disk_for(profile):
    os.environ.update(SOURCE_DATE_EPOCH="1797986544",TZ="UTC")
    app="app37-"+profile+".efi"
    data=checked(Path(app).read_bytes(),*TARGETS[profile])
    checked(Path("muyu.dtb").read_bytes(),66634,DTB)
    cfg=fixed("ram37.toml","a5a51ec4e50deee6c5ebb5854b49c724975ccdaa0b5386b456cf937c5558a0dc")
    entries=tomllib.loads(cfg.decode())["entry"]
    require(len(entries)==5 and all("args" not in e and "initrd" not in e for e in entries),"entries")
    files={"ram37.toml":"UniXNU/unixnu.toml",app:"muyu/Image","muyu.dtb":"muyu/muyu.dtb"}
    with tempfile.TemporaryDirectory() as d:
        disk=Path(d)/"data.fat"
        make_disk(disk,files,DISK_SIZE)
        verify_disk(disk,files)
        raw=disk.read_bytes()
    require(raw.count(data)==1 and raw.index(data)==OFFSET and raw.count(EMPTY)==1 and
            raw.index(EMPTY)==OFFSET+data.index(EMPTY),"report placement")
    return checked(raw,DISK_SIZE,TABLET if profile=="tablet" else MACHINE)


def candidate(base,disk):
    checked(base,SIZE,PARENT)
    checked(disk,DISK_SIZE,TABLET)
    require(len(disk)==DISK_SIZE and disk.count(EMPTY)==1 and disk.index(EMPTY)==REPORT,"locator")
    app=checked(Path("app37-tablet.efi").read_bytes(),*TARGETS["tablet"])
    require(disk[OFFSET:OFFSET+len(app)]==app,"board application")
    fd=fixed("SILICIUM_UEFI.fd","c6000897bcc69208d1007ef32a4a4f5eb386058da2a05756731c51425d7f346a")
    oldfd=checked(base[PAGE+N:FAT],3*MB,FD)
    require(len(fd)==len(oldfd) and board_table(fd,41)==board_table(oldfd,41),"board geometry")
    pos=PAGE+0x210
    require(struct.unpack_from("<Q",base,pos)[0]==0xc8000000+PREVIOUS,"old pointer")
    out=bytearray(base)
    out[PAGE+N:FAT]=fd
    out[FAT:FAT+DISK_SIZE]=disk
    struct.pack_into("<Q",out,pos,0xc8000000+REPORT)
    data=bytes(out)
    out[pos:pos+8]=base[pos:pos+8]
    out[PAGE+N:FAT+DISK_SIZE]=base[PAGE+N:FAT+DISK_SIZE]
    require(data[:PAGE]==base[:PAGE] and len(data)==SIZE<64*MB and out==base,"inverse")
    return checked(data,SIZE,TRIAL)

if __name__=="__main__":
    require(Path("/.dockerenv").is_file() and Path.cwd().parent.name.startswith("bundle-m37."),"lab only")
    for profile in TARGETS:
        d=disk_for(profile)
        name=profile+"37.fat"
        with Path(name).open("xb") as f:f.write(d)
        print(name,len(d),sha256(d).hexdigest(),hex(d.index(EMPTY)))
        if profile=="tablet":
            data=candidate(Path("ram04-m36.img").read_bytes(),d)
            with Path("ram37.img").open("xb") as f:f.write(data)
            print("ram37.img",len(data),sha256(data).hexdigest())
