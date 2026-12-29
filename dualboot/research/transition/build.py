# SPDX-License-Identifier: MIT
"""Use reviewed #M26/#M40 inputs without changing their source directories."""
from hashlib import sha256
from pathlib import Path
import json
import re
import subprocess
import sys


def require(ok, what):
    if not ok:
        raise ValueError(what)


def check():
    root = Path.cwd()
    require(root.name == "input" and Path("/tmp") in root.parents and
            re.fullmatch(r"bundle-m41\.[A-Za-z0-9]+", root.parent.name)
            and Path("/.dockerenv").is_file() and __debug__, "isolated container only")
    manifest = Path("../inputs.sha256").read_bytes()
    require(sha256(manifest).hexdigest() ==
            "4def16d4194b5996f9363dd513a67952ecbb7d8c0d7a0c1294704f6253c84b85", "input list")
    files = {}
    for line in manifest.decode().splitlines():
        digest, name = line.split()
        p = Path(name)
        require(p.is_file() and not p.is_symlink() and p.name == name and
                sha256(p.read_bytes()).hexdigest() == digest, name)
        files[name] = p
    require(len(files) == 18 and set(root.iterdir()) == {root/k for k in files}, "inputs")


def replace(s, before, after):
    require(s.count(before) == 1, before)
    return s.replace(before, after)


def vendor():
    # Same field selection as mapping/mount.py. Import the real Android 15
    # filter into a separate function, leaving the readers unmodified.
    fs = Path("fs_mgr.cpp").read_text()
    mount = Path("mount.cc").read_text()
    src = fs[:fs.index("*/")+2] + "\n" + mount[mount.index("enum Mode"):mount.index("static Fstab table()")]
    src = replace(src, "// MOUNT_FILTER", fs[fs.index("if (current_entry.fs_mgr_flags.first_stage_mount &&"):
                                             fs.index("// Skip mounting the root partition")])
    rows = []
    for line in Path("etc__fstab.qcom").read_text().splitlines():
        parts = line.partition("#")[0].split()
        if not parts:
            continue
        name, dest, kind, _, flags = parts
        flags = set(flags.split(","))
        require("slotselect_other" not in flags, "other")
        if "slotselect" not in flags and dest != "/data":
            continue
        require(not any(f.startswith("voldmanaged") for f in flags), "unexpected managed row")
        bits = [str(int(f in flags)) for f in ("slotselect", "slotselect_other", "first_stage_mount",
                                                "latemount", "formattable", "voldmanaged", "recoveryonly")]
        row = [json.dumps(name), json.dumps(name if name[0] != "/" else ""),
               "{" + ",".join(bits) + "}", json.dumps(kind), json.dumps(dest)]
        rows.append("{" + ",".join(row) + "}")
    require(len(rows) == 19, "vendor rows")
    return src + "\nconst Fstab vendor = {\n" + ",\n".join(rows) + "\n};\n"


def requests():
    # This is replay, not a second execution of Android services. Extract the
    # recorded calls and the modeled side effects independently of the oracle.
    lines = Path("again.txt").read_text().splitlines()+Path("decisions.log").read_text().splitlines()

    def one(pattern):
        rows = [m.groups() for line in lines if (m := re.fullmatch("PASS "+pattern, line))]
        require(len(rows)==1, pattern)
        return rows[0]

    out = []
    for slot in "ab":
        one(f"startup current={slot} previous=[01] case=0 cleanup_queued=1 direct_calls=0")
        def emit(label, calls, selected=False, report=-1):
            out.append('{"%s","%s","%s",%d,%d}' % (label, slot, calls, selected, report))
        for name in ("absent", "none", "merge-completed"):
            target, = one(f"cleanup current={slot} file={name} confirmed=1 reported=NONE "
                          "mark_unbootable=([-ab]) wait=0")
            require(target!=slot, "other slot")
            emit(name, "" if target=="-" else "U")
        for name in ("idle", "pending", "set-fails", "transport-fails", "post-fails", "reply-false"):
            seq, active, rc = one(f"reset current={slot} case={name} calls=([-SM]+) active=([ab]) returned=([01])")
            emit(name, seq.replace("-", ""), active==slot, int(rc))
        for name in ("clean", "retry-two"):
            mark, = one(f"vold {name} need=[01] rollback=0 counter_write=[01] mark_if_committed=([01])")
            emit(name, "M" if mark=="1" else "")
    return ("constexpr struct Request {const char *label,*current,*calls; bool selected; int report;} "
            "requests[]={\n" + ",\n".join(out) + "\n};\n")


def build(out, src):
    (out/"vendor.inc").write_text(vendor())
    (out/"requests.inc").write_text(requests())
    stage = Path("guest.cc").read_text().split("static void stage(void) {")[0]
    # Keep the structures in the two translation units distinct (ODR).
    stage = re.sub(r"\bRow\b", "StageRow", stage)
    stage = replace(stage, "bool slot_select, slot_select_other; } fs_mgr_flags;",
                    """bool slot_select, slot_select_other;
        bool first_stage_mount=false, late_mount=false, formattable=false;
        bool vold_managed=false, recovery_only=false; } fs_mgr_flags;
    std::string fs_type={}, mount_point={};""")
    (out/"stage.cc").write_text(stage+(src/"phase.cc").read_text())
    tree = replace(Path("tree.cc").read_text(), "    if(bound) CHECK(!umount",
                   """    const bool later=!mismatch && check_second_stage();
    if(bound) CHECK(!umount""")
    (out/"tree.cc").write_text(replace(tree, "return mismatch==0;", "return later;"))
    vm = replace(Path("vm.cc").read_text(), '#include "tree.cc"',
                 'bool prepare_stage(const char *const *,unsigned);\nbool check_second_stage();\n#include "tree.cc"')
    vm = replace(vm, "    int loop=fixture();", """    const char *names[8];
    for(unsigned i=0;i<8;i++) names[i]=plan[i].name;
    if(!prepare_stage(names,8)) finish("early-refused",__LINE__,0);
    int loop=fixture();""")
    vm = replace(vm, "    if (accepted) {", """    CHECK(same("/sys/class/block/loop0/size","0\\n",2));
    dprintf(1,"REMOVED maps=8 loop=empty\\n");
    if (accepted) {""")
    (out/"vm.cc").write_text(vm)
    for name in ("plan.h", "targets.h"):
        (out/name).write_bytes(Path(name).read_bytes())
    subprocess.run(["g++","-std=c++20","-O2","-Wall","-Wextra","-Werror","-static","-s",
                    "stage.cc","vm.cc","-o","init"],cwd=out,check=True,timeout=75)
    data = (out/"init").read_bytes()
    print("init",len(data),sha256(data).hexdigest())


if __name__=="__main__":
    check()
    require(len(sys.argv)==2 and re.fullmatch("trial[0-9]+",sys.argv[1]),"new trial")
    dest = Path.cwd().parent/sys.argv[1]
    dest.mkdir()
    build(dest,Path(__file__).resolve().parent)
