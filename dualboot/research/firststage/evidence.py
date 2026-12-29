# SPDX-License-Identifier: MIT
"""Require the precise stopping point in each isolated stock-init run."""
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from volumes import check, NAMES

PARTS = "odm product system system_dlkm system_ext vendor vendor_dlkm mi_ext".split()
CASES = {
    5: ("a", "both"), 6: ("b", "both"), 7: ("a", "b-only"), 8: ("b", "a-only"),
    9: ("a", "a-only"), 10: ("b", "b-only"), 11: ("a", "labels"),
    12: ("a", "both", "muyu"), 13: ("a", "both", "single"), 14: ("a", "both", "both"),
    15: ("a", "stock-a"), 16: ("a", "chain"),
}


def require(log, line, count=1):
    check(log.count(line) == count, "missing or unexpected marker " + line)


def stopped(log):
    require(log, "init first stage started!")
    require(log, "Failed to mount required partitions early")
    require(log, "Kernel panic - not syncing: Attempted to kill init! exitcode=0x00007f00")
    require(log, "init second stage started", 0)
    check(log.index("init first stage started!") < log.index("Failed to mount required") <
          log.index("Kernel panic"), "stop order")


def nodisk(log, slot):
    stopped(log)
    names = sorted([part + "_" + slot for part in NAMES] + ["metadata", "super"])
    for marker in ("waiting for their uevent(s): ", "not found after polling timeout: "):
        found = [line.split(marker, 1)[1].split(", ") for line in log.splitlines() if marker in line]
        check(found == [names], "unexpected partition list")
    require(log, "Created logical partition ", 0)


def observed(log, case):
    stopped(log)
    require(log, "nvme0n1: " + " ".join("p"+str(i) for i in range(1, 17)))
    mapped = re.findall(r"Created logical partition (\S+) on device /dev/block/(dm-\d+)", log)
    side = "_" + CASES[case][0]
    expected = [part + side for part in PARTS] + [part + side + "-cow" for part in PARTS[:2]]
    error = case in (7, 8, 11, 12, 13)
    if error:
        check(not mapped, "unexpected mapping")
    else:
        check([name for name, dm in mapped] == expected and len(set(dm for name, dm in mapped)) == 10,
              "wrong slot, count or alias")
    require(log, "Could not read logical partition metadata", int(case in (7, 8, 11)))
    require(log, "Logical partition metadata has invalid magic value", 2 if case in (7, 8) else 0)
    require(log, "Logical partition metadata has invalid geometry magic signature", 2 if case == 11 else 0)
    require(log, "realpath failed: /dev/block/by-name/super", int(case in (12, 13)))
    require(log, "avb_slot_verify failed, result: 6", int(not error and case != 16))
    require(log, "Failed to open AvbHandle", int(not error))
    for text in ("Invalid hash size:", "Failed to verify vbmeta digest", "vbmeta digest error isn't allowed"):
        require(log, text, int(case == 16))
    return len(mapped)


def main(root):
    for name, slot in (("serial-virt", "a"), ("serial-b", "b")):
        nodisk((root / name).read_text(), slot)
        print(name, slot, "9 requested partitions, stopped on timeout")
    for case in CASES:
        count = observed((root / "tests" / ("case%d.log" % case)).read_text(), case)
        print(case, *CASES[case], count, "mappings, expected stop")
    print("PASS 14 first-stage observations, zero Android startups")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
