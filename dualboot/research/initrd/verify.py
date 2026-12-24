# SPDX-License-Identifier: MIT
"""Check the archived serial transcripts and results, never invoking QEMU or a tablet."""
from pathlib import Path
import sys

GROUPS = {
    "a": ("efi-only", "clean", "protected", "direct", "audit4", "audit8"),
    "b": ("dt-only", "stale", "reserved"),
    "refuse": ("wrong", "size-fail", "read-fail", "bad-copy", "bad-bounds", "after-tree"),
    "panic": ("query", "read"),
}


def check(root, case, expected):
    def require(ok, message):
        if not ok:
            raise ValueError(f"{case} {message}")

    log = (root/(case+".log")).read_text()
    p = root/case/"dual/result"
    data = (p/"serial.log").read_bytes()
    require(log.count("PASS ") == 1 and "confirmed #M23 banner, notes, /init" in log, "Linux")
    require(data.count(b"muyu: start 0") == data.count(b"muyu: start 4") == 1 and
            data.count(b"muyu: picker ") == 2, "menu flow")
    require(data.count(b"vm: start GKI") == int(expected != "refuse"), "execution count")
    require(data.count(b"Kernel panic") == int(expected == "panic"), "panic count")
    require(data.count(b"EFI stub: Loaded initrd") ==
            int(case in {"stale", "reserved", "efi-only", "clean", "protected"}), "EFI provider")
    if expected == "refuse":
        require(b"vm: scratch released" in data and b"muyu: StartImage:" in data and
                b"muyu: picker 3200x2136 timeout 0" in data and (p/"failed.png").is_file(), "return")
        require(b"vm: restored prior tree" in data and b"MUYU-STAGE" not in data, "restore")
    else:
        require((p/"again.png").read_bytes() == (p/"default.png").read_bytes(), "reset frame")
        if expected == "panic":
            require(b"EFI stub: ERROR: Failed to load initrd" in data and
                    b"Kernel panic - not syncing: VFS: Unable to mount root fs" in data and
                    "forced QMP reset follows" in log and b"MUYU-STAGE" not in data, "negative control")
        else:
            require(data.count(f"cfg={expected} early={expected} later={expected} current={expected} "
                               "active=b sources=1".encode()) == 1, "stage")
            require(data.count(b"Load bootconfig: 865 bytes") == 1, "size")
    if case in {"direct", "audit4", "audit8"}:
        require(b"vm: target verified, only two address values in DT copy replaced" in data, "pair")
        if case.startswith("audit"):
            require("QMP match: source B, target A, original and destination trees, "
                    + case[-1] + "-byte pair" in log, "memory readback")
    print(f"{case:14s} {expected}")


if __name__ == "__main__":
    root, = sys.argv[1:]
    for expected, cases in GROUPS.items():
        for case in cases:
            check(Path(root), case, expected)
    print("PASS 17 virtual-menu experiments including two expected VFS panics requiring external reset")
