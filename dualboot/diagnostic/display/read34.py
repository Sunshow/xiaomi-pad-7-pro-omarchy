# SPDX-License-Identifier: MIT
"""Read-only decoder for the #M34 numeric Linux report. No boot decisions."""
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "combined"))
from read33 import decode as previous, require, fields

SCREEN = ("splash", "size", "label", "attributes", "no_other_reservation",
          "inside_ram", "no_old_pmem", "root_compatible", "gop", "framebuffer", "pixels")
POLICY = ("psci", "smc", "psci_enabled", "no_android_node", "no_uefi_map",
          "no_memory_override", "ufs_pair", "ramoops")
TARGET = ("started", "disable_ufs", "view_node", "verify_tree", "pointers", "slot_copy",
          "inert_fill", "restored")


def decode(lines):
    reports = [s for s in lines if s.startswith(("M34 ", "ramoops: M34 "))]
    require(not any(re.match(r"^(?:ramoops: )?M\d+ ", s) and s not in reports for s in lines),
            "mixed build reports")
    screen, policy, target = (int(v, 16) for v in fields(reports,
        r"M34 screen=([0-9a-f]{16}) policy=([0-9a-f]{16}) target=([0-9a-f]{16})"))
    result = previous([s.replace("M34 ", "M33 ", 1) for s in reports if not s.startswith("M34 screen=")])
    probe, _ = fields(reports, r"M34 probe=([0-9a-f]{16}) geometry=([0-9a-f]{4})")
    require(not (screen >> 11 or policy >> 8 or target >> 8), "reserved bits")
    require(not (screen or policy or target) or int(probe, 16) & 0x7fff == 0x7fff,
            "read without ownership")
    require(not screen & 0x600 or screen & 0x100, "missing GOP")
    require(not screen & 255 or screen & 1, "missing splash")
    require(target in (0, 1, 3, 7, 15, 31, 159, 191, 127, 255, 63), "invalid scratch steps")
    copy = result[-2].endswith("copy_verified=1")
    eligible = (screen & 255, policy) == (255, 255) and copy
    if copy:
        require(bool(target) == eligible, "scratch record missing or unexpected")
    if target:
        require(screen & 255 == policy == 255 and "copy=00000000000007ff" in
                next(s for s in reports if s.startswith("M34 check=")), "unexpected scratch input")
    for label, value, names in (("screen", screen, SCREEN), ("policy", policy, POLICY), ("target", target, TARGET)):
        missing = ",".join(name for idx, name in enumerate(names) if not value & (1 << idx))
        result.append(f"{label}={value:03x} missing={missing or '-'}")
    result.append(f"rehearsal_complete={int(eligible and screen == 2047 and target == 255)}")
    return result


if __name__ == "__main__":
    print(*decode(sys.stdin.read().splitlines()), sep="\n")
