# SPDX-License-Identifier: MIT
"""Rehearse the eight fstab destinations in a private diskless guest."""
from hashlib import sha256
from pathlib import Path
import json
import re
import subprocess
import sys

here = Path.cwd()
if (here.name != "probe" or not here.parent.name.startswith("bundle-m40.") or
        Path("/tmp") not in here.parents or not Path("/.dockerenv").is_file() or
        len(sys.argv)!=2 or (here/"tree").is_symlink() or not re.fullmatch("tree/trial[0-9]+", sys.argv[1])):
    raise SystemExit("use a fresh trial in the disposable lab")
if sha256(Path("geometry.py").read_bytes()).hexdigest() != "094853033cb6b75204106eb2a5e9ee0b2a517a70b1cd0c39d7ba350f3f089878":
    raise SystemExit("geometry")
sys.path.insert(0, str(here))
from geometry import require, pinned, parse
pinned("metadata.py", "7f1de30fdc71ffde6430001369425b452f4650245ebd2604e42d122757b30781")
pinned("diskless.py", "8953db37a4bd5b4290de7faefc992a11405c3f228645a763a2af3805c641d0c5")
pinned("gki.raw", "276924ebf7ce7594dadb2fea9bae554ec8ebd9447b67d091c99840c0da80ecd1")
from metadata import fixtures
from diskless import archive

fstab = pinned("tree/first-stage.fstab", "c869b5b794f0cd1bb907a2798919a50a1ccb5b5e31e112b486ae548ee4c8c15f")
targets = []
binds = []
for line in fstab.decode().splitlines():
    fields = line.partition("#")[0].split()
    if not fields or fields[2] != "erofs":
        continue
    name, dest, _, mode, opts = fields
    if "bind" in mode.split(","):
        binds.append(fields)
        continue
    require(mode == "ro" and {"logical","slotselect","first_stage_mount"} <= set(opts.split(",")), name)
    targets.append((name, dest))

require(binds == [["/mnt/vendor/mi_ext","/mi_ext","erofs","ro,bind","wait,nofail"]], "bind")
names = "system system_ext product mi_ext vendor vendor_dlkm system_dlkm odm".split()
require(targets == [(n, "/mnt/vendor/mi_ext" if n=="mi_ext" else "/"+n) for n in names], "fstab")
table = json.loads(pinned("super.json", "12fa9019b5b0efbf94ffa208d14f243be41500d3eb5eaff99ac5ea929207c11b"))[0]
header = pinned("tree/plan.h", "0868e9799c4c8100fef7be0f122dfab6b94ef4f1640de20665b7db795fdc428c")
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
plan = parse("\n".join(rows+["END"]), table, set(names))
items = []
for name, spans in plan.items():
    spans_cpp = ",".join("{"+",".join(map(str, s))+"}" for s in spans)
    items.append('{"'+name+'",'+str(len(spans))+',{'+spans_cpp+'}}')
require(header.decode()=="constexpr Partition plan[]={\n"+",\n".join(items)+"\n};\n", "AOSP plan")
images, labels = fixtures(plan)
inodes = pinned("tree/inodes.bin","1670c6d840cea21965c9cff19e8326e319c01d1c3f10ed59a1b0bb37471726e1")
require(len(inodes)==4096 and plan["system_a"]==[[0,1686960,12748800]]
        and (206324+1)*4096 < table["system_a"]["fsbytes"], "system directory page")
paths = [(name+"_a", "/tree" + ("" if name=="system" else dest)) for name, dest in targets]
out = Path(sys.argv[1])
out.mkdir()
(out/"targets.h").write_text("constexpr struct Target {unsigned part; const char *path;} targets[]={\n"+
    "".join('{'+str(list(plan).index(n))+',"'+d+'"},\n' for n,d in paths)+"};\n")
(out/"plan.h").write_bytes(header)
code = pinned("tree/init.cc", "4f4c0a19344597307d81074b31712f55ae0eea4b52da3e1d7ceeedd2c5470e54").decode()
(out/"tree.cc").write_bytes(pinned("tree/tree.cc", "6665be0b9f04b825108168e9de423f58ce81c1af96dd7a94e803abae11ef14ae"))
# Keep the original VM guard, mapping checks and teardown. The extra page is
# copied only into the new tmpfs file before closing its only writable handle.
changes = [
    ("    CHECK(!close(f));\n    int backing=", '''    char page[4096];
    int extra=open("/inodes",O_RDONLY|O_NOFOLLOW);
    CHECK(extra>=0 && read(extra,page,sizeof(page))==4096 && !close(extra));
    CHECK(pwrite(f,page,4096,6527385600ULL+206324ULL*4096)==4096);
    CHECK(!close(f));
    int backing='''),
    ("int main() {", '#include "tree.cc"\nint main() {'),
    ("    CHECK(nrow==15 && nmap==8 && edges==30 && mounts==8);",
     """    CHECK(nrow==15 && nmap==8 && edges==30 && mounts==8 && identities==103);
    bool accepted=check_tree();"""),
    ("    if (samples) {\n        CHECK(identities==103);",
     "    if (accepted) {\n        CHECK(identities==103);"),
    ('finish("clean",__LINE__,0);', 'finish(accepted?"clean":"rejected-clean",__LINE__,0);')
]
for old, new in changes:
    require(code.count(old)==1, "source anchor")
    code = code.replace(old, new)
(out/"vm.cc").write_text(code)
subprocess.run(["g++","-std=c++20","-O2","-Wall","-Wextra","-Werror","-static","-s",
                out/"vm.cc","-o",out/"init"],check=True,timeout=60)
init = (out/"init").read_bytes()
print("init", len(init), sha256(init).hexdigest())
content = [(d,0o40755,b"",0,0) for d in ("dev","sys","proc","ram","mnt","tree","images","roots")]
content.extend([("dev/console",0o20600,b"",5,1), ("init",0o100755,init,0,0),
                ("scenario",0o100444,b"pages",0,0), ("inodes",0o100444,inodes,0,0)])
content.extend(("images/"+n,0o100444,b,0,0) for n,b in images.items())
content.extend(("roots/"+n,0o100444,b,0,0) for n,b in labels.items())
for case, bad in (("normal",set()), ("swap",{1,2}), ("alias",{3}), ("missing",{8})):
    folder = out/case
    folder.mkdir()
    rd = archive(content+[("case",0o100444,case.encode(),0,0)])
    (folder/"rd").write_bytes(rd)
    print("test", case, sha256(rd).hexdigest())
    args = ["qemu-system-aarch64","-machine","virt,accel=tcg,gic-version=3,virtualization=off",
            "-cpu","cortex-a710","-nodefaults","-net","none","-display","none","-monitor","none",
            "-serial","file:serial","-m","3072","-no-reboot","-kernel",str(here/"gki.raw"),
            "-initrd","rd","-append","console=ttyAMA0 earlycon=pl011,0x09000000 loglevel=6 init=/init panic=1"]
    subprocess.run(args,cwd=folder,check=True,timeout=50)
    log = (folder/"serial").read_bytes().replace(b"\r",b"").decode(errors="replace")
    trace = [s for s in log.splitlines() if s.startswith(("TARGET ","REJECT ","BIND ","TREE ","ROOTS ","LINEAR "))]
    print(*trace,sep="\n")
    result = "rejected-clean" if bad else "clean"
    entries = sum(labels[n].count(b"\0")-2 for i,(n,d) in enumerate(paths) if i not in bad)
    expected = [f"REJECT {n} at {d}" if i in bad else f"TARGET {n} {d} ro" for i,(n,d) in enumerate(paths)]
    expected.append({"alias":"BIND only-alias", "missing":"BIND missing"}.get(case, "BIND same-root ro"))
    expected.append(f"TREE mismatches={sum(1<<i for i in bad)} entries={entries} returned=8")
    if not bad:
        expected.append("ROOTS entries=103 cross_reads=7")
    require("Kernel panic" not in log and "Linux version 6.1.75-android14" in log and
            "Restarting system" in log and trace[:-1]==expected and
            re.fullmatch("LINEAR mode=pages result="+result+r" line=\d+ errno=0 maps=8 rows=15 edges=30 mounts=8",
                         trace[-1]), case)
    print("PASS", case, result)
