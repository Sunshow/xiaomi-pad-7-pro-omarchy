# SPDX-License-Identifier: MIT
"""Compare AOSP table construction with two saved, decoded LP records. No device."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

PINS = {
    "super.json": "12fa9019b5b0efbf94ffa208d14f243be41500d3eb5eaff99ac5ea929207c11b",
    "first-stage.fstab": "c869b5b794f0cd1bb907a2798919a50a1ccb5b5e31e112b486ae548ee4c8c15f",
    "utility.cpp": "a101896ab4ea2b73a7708fb5b40d5fb06232fe85b8c840127cc6a4c8acefee77",
    "fs_mgr_dm_linear.cpp": "a47d7407e4db442ca3355b17e9c6fd80b0f72dd944dd3827ef7113f4b9738adf",
    "metadata_format.h": "6fc7d8e07bb408c94627168ad33d063e4a7eb74a233d0d5b2e6a51afb70abd88",
    "check_slot_consumers.py": "3b9346d250e0e54ff11bfc0df81ee5d95142345dab706e4cc98f171e5c45b691",
    "stage.log": "88cfaab2848678fa024fbcfb330c359625d700efafd2190cdb8a484fb35df0a7",
    "vm-stage/ok/dual/result/serial.log": "93af6b9dcfb26103716ec60675068c19114a5c033538ed4f19e8edeedc59ced4",
}


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def load(pins):
    cwd = Path.cwd()
    require(__debug__ and Path("/.dockerenv").is_file() and cwd.name == "mapping26"
            and Path("/tmp") in cwd.parents, "use a disposable build")
    texts = {}
    for name, digest in pins.items():
        path = Path(name)
        require(path.is_file() and cwd in path.resolve().parents, name)
        data = path.read_bytes()
        require(sha256(data).hexdigest() == digest, name)
        texts[name] = data.decode()
    return texts


def program(code, data):
    with TemporaryDirectory() as td:
        cpp, exe = Path(td)/"fixture.cc", Path(td)/"fixture"
        cpp.write_text(code)
        subprocess.run(["g++", "-std=c++20", "-O1", "-Wall", "-Wextra", "-Werror",
                        "-fsanitize=address,undefined", "-fno-sanitize-recover=all",
                        str(cpp), "-o", str(exe)], check=True, timeout=90)
        return subprocess.check_output([str(exe)], input=data, text=True, timeout=10)


def build(src):
    from check_slot_consumers import function, excerpt
    dm, util, fmt = [src[f] for f in ("fs_mgr_dm_linear.cpp", "utility.cpp", "metadata_format.h")]
    headers = "".join(excerpt(t, "/*", "*/") + "*/\n" for t in (dm, util, fmt))
    macros = "".join(excerpt(fmt, "#define "+s+" ", "\n")+"\n" for s in
                     ("LP_TARGET_TYPE_LINEAR", "LP_TARGET_TYPE_ZERO",
                      "LP_PARTITION_ATTR_READONLY", "LP_PARTITION_ATTR_DISABLED"))
    code = function(util, "uint32_t SlotNumberForSlotSuffix(")
    for fn in ("std::unique_ptr<LpMetadata> ReadCurrentMetadata(",
               "bool CreateDmTableInternal(", "bool CreateLogicalPartitions(const LpMetadata&"):
        code += function(dm, fn)
    return headers + macros + Path("tables.cc").read_text().replace("// AOSP_TABLES", code)


def scenario_rows(src):
    lines = src["stage.log"].splitlines()
    menu, = [s for s in src["vm-stage/ok/dual/result/serial.log"].splitlines()
             if s.startswith("MUYU-STAGE ")]
    results = {}
    for line in lines + ["PASS menu "+menu]:
        ok, name, tag, *rest = line.split()
        require(ok=="PASS" and tag=="MUYU-STAGE" and name not in results, name)
        results[name] = dict(s.split("=") for s in rest)
    require(len(results)==13, "stage samples")
    return results


def run():
    src = load(PINS)
    tables = json.loads(src["super.json"])[:2]
    names = set()
    for text in src["first-stage.fstab"].splitlines():
        fields = text.partition("#")[0].split()
        if fields and "logical" in fields[4].split(","):
            require({"slotselect","first_stage_mount"} <= set(fields[4].split(",")), "fstab")
            names.add(fields[0])
    require(len(names)==8, "logical names")
    feed = []
    for table in tables:
        feed.append(str(len(table)))
        for name, part in table.items():
            ext = part["extents"]
            feed.append(f"{name} {part['flags']} {len(ext)}")
            for pos, size in ext:
                require(pos is not None and pos%512==0 and size%512==0 and
                        0 < pos < pos+size <= 11274289152, "extent")
                feed.append(f"{pos//512} {size//512}")
    rows = scenario_rows(src)
    # Non-normal cases are not fed through the ordinary mapping path.
    normal = {k:r for k,r in rows.items() if r["mode"]=="0" and r["fstab"]=="Q"}
    require(set(rows)-set(normal)=={"system-recovery","sbin-only","missing-fstab","charger"},
            "unexpected profile")
    feed.extend("_"+r["early"] for r in normal.values())
    lines = iter(program(build(src), "\n".join(feed)+"\n").splitlines())
    for label, row in normal.items():
        early = row["early"]
        index = "ab".index(early)
        require(next(lines) == f"META {index}", "metadata source")
        table, seen, short, targets, writable = tables[index], set(), {}, 0, 0
        for line in lines:
            if line == "END":
                break
            tag, name, ro, *ranges = line.split()
            require(tag=="TABLE" and name not in seen, "duplicate")
            seen.add(name)
            item = table[name]
            require(int(ro)==(item["flags"]&1), name)
            cursor, expected = 0, []
            for pos, size in item["extents"]:
                expected.extend([cursor//512, size//512, pos//512])
                cursor += size
            require(list(map(int,ranges))==expected and cursor==item["bytes"], name)
            if name.endswith("-cow"):
                writable += int(ro=="0")
                continue
            require(name.endswith("_"+early) and name[:-2] in names and ro=="1"
                    and item["format"]=="EROFS", name)
            targets += len(ranges)//3
            if cursor < item["fsbytes"]:
                short[name] = item["fsbytes"] - cursor
        else:
            raise ValueError("truncated")
        require(seen == set(table) and writable==2, "partition coverage")
        require({n+"_"+early for n in names} <= seen, "missing fstab entry")
        require(short == ({} if index==0 else {"mi_ext_b":50622464}), "short length")
        same = row["cfg"] == early == row["later"] == row["current"]
        require(row["active"]=="b" and same==(label in {"a","a-agree","profile","menu"}), label)
        print(f"PASS {label:12} slot={early} metadata={index} logical=8 linear={targets}"
              f" writable_cow={writable} short={sum(short.values())} coherent={int(same)}")
    require(next(lines,None) is None, "unexpected output")
    print("PASS 9 ordinary mapping cases, 4 excluded. No device-mapper calls.")


if __name__ == "__main__":
    run()
