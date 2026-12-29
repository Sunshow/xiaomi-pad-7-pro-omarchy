# SPDX-License-Identifier: MIT
"""Private MUYU / 48 on the known MUYU boot header. No platform write interface."""
from pathlib import Path
from hashlib import sha256
import os, struct, tempfile, tomllib
from pack import DISK_SIZE, make_disk, verify_disk, require, PAGE, MB
from pack_m21 import checked, board_table, N, FAT, DTB, SIZE, EMPTY, OFFSET, FD
from pack36 import TRIAL as PARENT, REPORT as PREVIOUS

REPORT=OFFSET+0x2448600
TARGETS={"tablet":(38045696,"57b569b93fa558ee8dd869750c6664191cc1824f3a024c5d35dc51cc6fe5dc35"),
         "machine":(38030848,"0d25d0888429fd4677732a16aff402f5fa0396293b60f8dc77877e79c059f811")}

def fixed(name,pin):
    p=Path(name)
    data=p.read_bytes()
    require(not p.is_symlink() and sha256(data).hexdigest()==pin,name)
    return data

def disk_for(profile):
    os.environ.update(SOURCE_DATE_EPOCH="1797986544",TZ="UTC")
    app="app48-"+profile+".efi"
    data=checked(Path(app).read_bytes(),*TARGETS[profile])
    checked(Path("muyu.dtb").read_bytes(),66634,DTB)
    cfg=fixed("ram48.toml","287e1938158f731bab034f322f301185b33540fc59c9a8949e18f43a629f09cc")
    parsed=tomllib.loads(cfg.decode())
    require(parsed["boot"]==dict(default="omarchy",timeout=15,fallback_timeout=15,rotate=0),"boot")
    entries=parsed["entry"]
    require([e["id"] for e in entries]==["omarchy","reset","shutdown","fastboot","nativeA48"] and
            all("args" not in e and "initrd" not in e for e in entries),"entries")
    files={"ram48.toml":"UniXNU/unixnu.toml",app:"muyu/Image","muyu.dtb":"muyu/muyu.dtb"}
    with tempfile.TemporaryDirectory() as d:
        disk=Path(d)/"data.fat"
        make_disk(disk,files,DISK_SIZE)
        verify_disk(disk,files)
        raw=disk.read_bytes()
    require(raw.count(data)==1 and raw.index(data)==OFFSET and raw.count(EMPTY)==1 and
            raw.index(EMPTY)==OFFSET+data.index(EMPTY),"report placement")
    return raw

def candidate(base,disk):
    checked(base,SIZE,PARENT)
    require(len(disk)==DISK_SIZE and disk.count(EMPTY)==1 and disk.index(EMPTY)==REPORT,"locator")
    app=checked(Path("app48-tablet.efi").read_bytes(),*TARGETS["tablet"])
    require(disk[OFFSET:OFFSET+len(app)]==app and disk==disk_for("tablet"),"board application")
    fd=fixed("SILICIUM_UEFI.fd","25c855c99b04947d3653a6d48dddc3624c25c1e890cac89d6ae960e46a7ca564")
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
    return data

if __name__=="__main__":
    require(Path("/.dockerenv").is_file() and Path.cwd().parent.name.startswith("menu48."),"lab only")
    for profile in TARGETS:
        d=disk_for(profile)
        name=profile+"48.fat"
        with Path(name).open("xb") as f:f.write(d)
        print(name,len(d),sha256(d).hexdigest(),hex(d.index(EMPTY)))
        if profile=="tablet":
            data=candidate(Path("ram04-m36.img").read_bytes(),d)
            with Path("ram48.img").open("xb") as f:f.write(data)
            print("ram48.img",len(data),sha256(data).hexdigest())
