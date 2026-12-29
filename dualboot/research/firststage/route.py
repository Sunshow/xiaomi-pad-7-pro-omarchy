# SPDX-License-Identifier: MIT
"""Only a disposable disk image, no real storage or networking."""
import re
import struct
import subprocess
import sys
from pathlib import Path
from hashlib import sha256
sys.path.insert(0,str(Path(__file__).absolute().parent))
from volumes import check, read, create, isolated

def run(tag,slot,profile,bus="qemu"):
    isolated()
    check(re.fullmatch(r"case[0-9]+",tag) and slot in ("a","b"),"case")
    base=Path.cwd()
    exe="/usr/bin/qemu-system-aarch64"
    read(exe,"819ec1020c52a5a951f22d3c9ef5bdddef7c0dd61c589dc0fc8edb2ba311bbb2")
    read("gki.raw","276924ebf7ce7594dadb2fea9bae554ec8ebd9447b67d091c99840c0da80ecd1")
    name, pin = {"a":("a-virt","b62112ca4395b88d916d3c81622e4f84329977e8d6cd428fc194c765378390d5"),
                 "b":("sample-virt","97e0fc4f19b67d57cf0f6704212503208275395a84f348a6c4848f5690bc8650")}[slot]
    data=read(name,pin)
    cfg=data[-885:-20]
    check(data[-20:]==struct.pack("<II",len(cfg),sum(cfg))+b"#BOOTCONFIG\n","original trailer")
    check(bus in ("qemu","muyu","single","both"),"bus")
    def update(cfg,key,old,new):
        line=b"androidboot."+key+b"="+old+b"\n"
        check(cfg.count(line)==1,key)
        return cfg.replace(line,line.replace(old,new))
    if bus in ("qemu","both"):
        cfg=update(cfg,b"boot_devices",b"soc/1d84000.ufshc",b"4010000000.pcie")
    if bus in ("single","both"):
        cfg=update(cfg,b"bootdevice",b"1d84000.ufshc",b"4010000000.pcie")
    data=data[:-885]+cfg+struct.pack("<II",len(cfg),sum(cfg))+b"#BOOTCONFIG\n"
    out=base/tag
    out.mkdir(mode=0o700)
    print(slot,profile,*create(out/"guest.raw",profile),flush=True)
    (out/"initrd").write_bytes(data)
    args=[exe,"-no-user-config","-nodefaults","-machine","virt,accel=tcg,gic-version=3,virtualization=on",
          "-cpu","cortex-a710","-smp","2","-net","none","-display","none","-monitor","none",
          "-serial","file:serial","-m","2048","-no-reboot","-kernel",str(base/"gki.raw"),"-initrd","initrd",
          "-append","console=ttyAMA0 earlycon=pl011,0x09000000 loglevel=7 ignore_loglevel printk.devkmsg=on init=/init bootconfig panic=1",
          "-drive","file=guest.raw,format=raw,if=none,id=sim,snapshot=on",
          "-device","nvme,drive=sim,serial=synthetic,addr=0x1,logical_block_size=4096,physical_block_size=4096"]
    subprocess.run(args,check=True,timeout=45,cwd=out,stdin=subprocess.DEVNULL)
    log=(out/"serial").read_bytes()
    print(sha256(log).hexdigest())
    for line in log.decode(errors="replace").splitlines():
        if "nvme0n1:" in line or "] init:" in line or "Kernel panic" in line:
            print(line[:325])

if __name__=="__main__":
    run(*sys.argv[1:])
