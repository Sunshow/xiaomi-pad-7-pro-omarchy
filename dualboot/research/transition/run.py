# SPDX-License-Identifier: MIT
"""Exercise both stages in one guest. No real disks, services or HAL."""
from hashlib import sha256
from pathlib import Path
import json
import re
import struct
import subprocess
import sys

src = Path(__file__).resolve().parent
sys.path.insert(0,str(src))
from build import check, require, build

check()
sys.path.insert(0,str(Path.cwd()))
from diskless import archive
from metadata import fixtures
from geometry import parse

require(len(sys.argv)==2 and re.fullmatch("trial[0-9]+",sys.argv[1]),"new trial")
dest = Path.cwd().parent/sys.argv[1]
dest.mkdir()
build(dest,src)
table = json.loads(Path("super.json").read_text())[0]
rows = ["META 0"]
for name, part in sorted(table.items()):
    if name.endswith("-cow"):
        rows.append("TABLE "+name+" 0")
        continue
    cursor = 0
    row = "TABLE "+name+" 1"
    for start, size in part["extents"]:
        row += f" {cursor//512} {size//512} {start//512}"
        cursor += size
    rows.append(row)
names = "system system_ext product mi_ext vendor vendor_dlkm system_dlkm odm".split()
plan = parse("\n".join(rows+["END"]),table,set(names))
images, labels = fixtures(plan)
dirs = "dev sys proc ram mnt tree images roots lib lib/modules first_stage_ramdisk system system/bin sbin".split()
content = [(d,0o40755,b"",0,0) for d in dirs]
content.extend([("dev/console",0o20600,b"",5,1),("init",0o100755,(dest/"init").read_bytes(),0,0)])
def ro(path, data=b""):
    return (path,0o100400,data,0,0)
content += [ro("scenario",b"pages"),ro("inodes",Path("inodes.bin").read_bytes()),
            ro("lib/modules/modules.load"),ro("lib/modules/modules.load.recovery")]
content += [ro("images/"+n,data) for n,data in images.items()]
content += [ro("roots/"+n,data) for n,data in labels.items()]

# Independent expectations. Each character in cuts is the next target before
# the first request and after each simulated call, not after a partial GPT write.
replays = {"absent":("-","b",-1), "none":("-","b",-1), "clean":("-","b",-1), "idle":("-","b",1),
           "merge-completed":("U","bx",-1), "retry-two":("M","bb",-1),
           "pending":("SM","baa",1), "transport-fails":("SM","baa",0), "post-fails":("SM","baa",0),
           "reply-false":("SM","baa",1), "set-fails":("S","bb",0)}
early = {"dt-b":("a","b",0), "cfg-b":("b","b",0), "missing-fstab":("a","a",0),
         "recovery":("a","a",1), "charger":("a","a",2)}
tree = {"missing":(256,103), "alias":(8,99), "swap":(6,75)}
late = {"cmd-b":"b","property-b":"b","agree":"a"}
cases = [*replays,*early,*tree,*late,"unknown"]
def boot(case):
    out = dest/case
    out.mkdir()
    files = content.copy()
    profile = case if case in replays or case=="unknown" else "absent"
    files += [ro("profile",profile.encode()),ro("case",(case if case in tree else "normal").encode())]
    if case!="missing-fstab":
        files += [ro("first_stage_ramdisk/fstab.qcom",Path("first-stage.fstab").read_bytes())]
    if case=="dt-b":
        files += [ro("lab-dt"),("fixture",0o40755,b"",0,0),ro("fixture/slot_suffix",b"_b\0")]
    if case=="property-b":
        files.append(ro("lab-property"))
    if case=="recovery":
        files.append(ro("system/bin/recovery"))
    slot, resolved, mode = early.get(case,("a","a",0))
    body = (f"androidboot.hardware=qcom\nandroidboot.slot_suffix=_{slot}\n"
            "androidboot.force_normal_boot='0'\nandroidboot.boot_devices=lab-bus\n"
            "androidboot.bootdevice=lab-one\n").encode()
    if case=="charger":
        body += b"androidboot.mode=charger\n"
    body = body.ljust(865,b"\n")
    rd = archive(files).ljust(22336719,b"\0")+body+struct.pack("<II",len(body),sum(body))+b"#BOOTCONFIG\n"
    require(len(rd)==22337604,"ramdisk")
    (out/"rd").write_bytes(rd)
    cmd = "console=ttyAMA0 earlycon=pl011,0x09000000 loglevel=6 init=/init bootconfig panic=1 "
    if case in ("agree","cmd-b"):
        cmd += "androidboot.slot_suffix=_"+late[case]+" "
    cmd = (cmd+"lab.pad=").ljust(1436,"z")
    args = ["qemu-system-aarch64","-machine","virt,accel=tcg,gic-version=3,virtualization=off",
            "-cpu","cortex-a710","-nodefaults","-net","none","-display","none","-monitor","none",
            "-serial","file:serial","-m","3072","-no-reboot","-kernel",str(Path.cwd()/"gki.raw"),
            "-initrd","rd","-append",cmd]
    subprocess.run(args,cwd=out,timeout=42,check=True)
    log = (out/"serial").read_bytes().replace(b"\r",b"").decode(errors="replace")
    trace = [s for s in log.splitlines() if s.startswith(
        ("EARLY ","LATE ","REQUEST ","TREE ","ROOTS ","REMOVED ","LINEAR "))]
    print("TEST",case,sha256(rd).hexdigest(),*trace,sep="\n")
    expected = [f"EARLY cfg=_{slot} read=_{resolved} mode={mode} valid={int(case not in early)}"]
    if case in early:
        result = "early-refused"
        counts = "maps=0 rows=0 edges=0 mounts=0"
    else:
        result = "rejected-clean"
        counts = "maps=8 rows=15 edges=30 mounts=8"
        mismatch, entries = tree.get(case,(0,103))
        if not mismatch:
            after = late.get(case,"a")
            expected.append(f"LATE property=_{after} firmware=_{after} count=3 current={after} "
                            f"active=b sources={1+int(case in late)}")
            if after=="a" and profile in replays:
                calls,cuts,report = replays[profile]
                expected.append(f"REQUEST profile={profile} calls={calls} cuts={cuts} reported={report}")
                if calls=="-":
                    result = "clean"
        expected += [f"TREE mismatches={mismatch} entries={entries} returned=8","REMOVED maps=8 loop=empty"]
        if result=="clean":
            expected += ["ROOTS entries=103 cross_reads=7"]
    require("Linux version 6.1.75-android14" in log and "Restarting system" in log and
            not re.search(r"Kernel panic|unpacking failed|Assertion|BUG:|Oops:",log)
            and trace[:-1]==expected and re.fullmatch("LINEAR mode=pages result="+result+
                r" line=\d+ errno=0 "+counts,trace[-1]),(case,expected))
    print("PASS",case,result)
for case in cases:
    boot(case)
print("PASS total",len(cases))
