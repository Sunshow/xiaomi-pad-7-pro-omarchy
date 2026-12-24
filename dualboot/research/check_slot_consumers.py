# SPDX-License-Identifier: MIT
"""Exercise pinned userspace readers in a disposable build. No block devices.

Only the generated, temporary C++ program contains third-party excerpts.
Keep their notices. The inputs must match the archived source revisions.
"""
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import re
import subprocess

PINS = {
    "qti.cpp": "18c62d0cee634fc9874f3f2427fe57a7ddfc986305a7ad8c37be517ccd548909",
    "gpt.h": "a5eab055230ccf9ae3479890d09b917bf316b40cebd7494c35ff5c4e7fa17f67",
    "slotselect.cpp": "6152474ad085e683b143cc956da7e0e1706c77dc917180be416ec998e8006465",
    "first-stage.fstab": "c869b5b794f0cd1bb907a2798919a50a1ccb5b5e31e112b486ae548ee4c8c15f",
}


def load(name):
    b = Path(name).read_bytes()
    if sha256(b).hexdigest() != PINS[name]:
        raise ValueError(name)
    return b.decode()


def excerpt(source, left, right):
    start = source.index(left)
    return source[start:source.index(right, start+len(left))]


def function(source, prototype):
    return excerpt(source, prototype, "\n}") + "\n}\n"


def build():
    q, h, fs, table = map(load, PINS)
    rows = []
    for line in table.splitlines():
        fields = line.partition("#")[0].split()
        if not fields:
            continue
        flags = set(fields[4].split(","))
        if "slotselect_other" in flags:
            raise ValueError("new slotselect_other row")
        if "slotselect" in flags:
            path = fields[0]
            if not re.fullmatch(r"[a-zA-Z0-9_/-]+", path):
                raise ValueError("unsupported path")
            rows.append((path, "logical" in flags))
    if len(rows) != 19 or len({p for p, logical in rows if logical}) != 8:
        raise ValueError("different fstab")
    entries = "".join('{"%s", "%s", {true,false}},\n' % (p, p if logical else "") for p, logical in rows)
    src = "".join(excerpt(t, "/*", "*/")+"*/\n" for t in (q, h, fs))
    src += r'''
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <string>
#include <vector>
#define PROPERTY_VALUE_MAX 92
#define ALOGE(...) ((void)0)
static const char* prop;
static std::string config;
static unsigned char flags[2];
unsigned get_number_slots() { return 2; }
void property_get(const char* k, char* v, const char* fallback) {
    assert(!strcmp(k,"ro.boot.slot_suffix"));
    snprintf(v, PROPERTY_VALUE_MAX, "%s", prop ? prop : fallback);
}
struct Row {
    std::string blk_device, logical_partition_name;
    struct { bool slot_select, slot_select_other; } fs_mgr_flags;
};
using Fstab = std::vector<Row>;
std::string fs_mgr_get_slot_suffix();
void fs_mgr_get_boot_config(const std::string& key, std::string *out) {
    assert(key=="slot_suffix");
    *out = config;
}
'''
    for macro in ["MAX_GPT_NAME_SIZE", "AB_SLOT_A_SUFFIX", "AB_SLOT_B_SUFFIX",
                  "AB_PARTITION_ATTR_SLOT_ACTIVE", "AB_PARTITION_ATTR_BOOT_SUCCESSFUL"]:
        src += excerpt(h, "#define "+macro, "\n")+"\n"
    src += excerpt(q, "#define BOOT_SLOT_PROP ", "\n")+"\n"
    src += excerpt(q, "const char *slot_suffix_arr", "enum part_stat_result_type")
    src += r'''
int get_partition_attribute(const char* name, part_attr_type attr) {
    assert(!strcmp(name,"boot_a") || !strcmp(name,"boot_b"));
    assert(attr==ATTR_SLOT_ACTIVE || attr==ATTR_BOOT_SUCCESSFUL);
    unsigned mask = attr==ATTR_SLOT_ACTIVE ? AB_PARTITION_ATTR_SLOT_ACTIVE : AB_PARTITION_ATTR_BOOT_SUCCESSFUL;
    return !!(flags[name[5]=='b'] & mask);
}
'''
    src += function(q, "static int boot_control_check_slot_sanity(")
    src += function(q, "unsigned get_current_slot()")
    src += function(q, "int get_active_boot_slot()")
    # Use only the ordinary GPT path of this function, excluding the guest VM branch.
    check = function(q, "int is_slot_marked_successful(")
    src += check[:check.index("{")+1]+"\n"+check[check.index("\tint attr = 0;"):]
    src += excerpt(fs, "static std::string other_suffix(", "namespace android {")
    src += "\nconst Fstab base = {\n"+entries+"};\n"
    src += r'''
void verify(const char* label, const char* boot, const char* os, int a, int b,
            int want_current, int want_active, int want_success, bool aligned) {
    prop=os; config=boot; flags[0]=a; flags[1]=b;
    Fstab f=base;
    bool parsed=fs_mgr_update_for_slotselect(&f);
    int current=get_current_slot(), active=get_active_boot_slot(), success=is_slot_marked_successful(current);
    assert(current==want_current && active==want_active && success==want_success);
    assert(parsed==!config.empty());
    bool match=parsed && os && (config=="_a" || config=="_b") && config==os && config==slot_suffix_arr[current];
    for (size_t i=0; i<f.size(); ++i) {
        assert(f[i].blk_device==base[i].blk_device+config);
        if (!base[i].logical_partition_name.empty())
            assert(f[i].logical_partition_name==base[i].logical_partition_name+config);
    }
    assert(match==aligned);
    printf("PASS %-18s fstab=%s current=%d active=%d success=%d consistent=%d\n",
           label, parsed ? config.c_str() : "refused", current, active, success, match);
}
int main() {
    verify("B on B","_b","_b",0x72,0x67,1,1,1,true);
    verify("A on B","_a","_a",0x72,0x67,0,1,1,true);
    verify("A on A","_a","_a",0x77,0x62,0,0,1,true);
    verify("B on A","_b","_b",0x77,0x62,1,0,1,true);
    verify("A unconfirmed","_a","_a",0x32,0x67,0,1,0,true);
    verify("OS disagrees","_a","_b",0x72,0x67,1,1,1,false);
    verify("absent property","_a",nullptr,0x72,0x67,0,1,1,false);
    verify("absent config","","_a",0x72,0x67,0,1,1,false);
    verify("invalid prefix","_bX","_bX",0x72,0x67,1,1,1,false);
    verify("invalid suffix","_z","_z",0x72,0x67,0,1,1,false);
    printf("PASS %zu slotselect rows, no actual HAL, mount, writes or reboot\n", base.size());
}
'''
    return src


if __name__ == "__main__":
    source = build()
    with TemporaryDirectory() as wd:
        path = Path(wd)
        (path/"test.cc").write_text(source)
        subprocess.run(["g++", "-std=c++17", "-Wall", "-Wextra", "-Werror", "-O2",
                        "test.cc", "-o", "test"], cwd=wd, check=True)
        subprocess.run(["./test"], cwd=wd, timeout=5, check=True)
