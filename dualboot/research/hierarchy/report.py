# SPDX-License-Identifier: MIT
"""Check observed masks against synthetic records only, with no device logs."""
import struct
import subprocess
from compare import make, check


def probe(record):
    return subprocess.check_output(["./observe"], input=record).decode().strip().split()


def main():
    counters = {"flat": 0, "nested": 0, "invalid": 0}
    for label in ["ordinary", "child", "parent", "both", "storage", "slot-child", "opaque"]:
        raw = make(label, "b")
        check(raw[:865].count(b"\0") == 1 and raw[864] == 0, "NUL")
        cfg, slot, xbc, code, detail, copy = probe(raw)
        check((cfg, slot, xbc, copy) == ("4583", "1", "19a11", "00000"), (label, cfg, slot, xbc, copy))
        print(label, cfg, slot, xbc, code, detail, copy)
        if label == "ordinary":
            check((code, detail) == ("04", "000000"), "flat syntax")
            counters["flat"] += 1
        else:
            check(code == "05" and int(detail, 16) >> 20 in (2, 3), "hierarchy")
            counters["nested"] += 1
    for extra in (b"androidboot.lab=one\nandroidboot.lab=one\n",
                  b"androidboot.slot_suffix=_b\n", b"androidboot.slot_suffix=_a\n",
                  b"androidboot.hardware=qcom\n", b"androidboot.hardware=other\n"):
        raw = make("ordinary", "b")
        body = (raw[:864].rstrip(b"\n") + b"\n" + extra).ljust(864, b"\n") + bytes(1)
        record = body + struct.pack("<II", len(body), sum(body)) + b"#BOOTCONFIG\n"
        _, _, xbc, code, detail, copy = probe(record)
        check((xbc, code, int(detail, 16) >> 20, copy) == ("10000", "05", 1, "00000"), "duplicate")
        counters["invalid"] += 1
    print("PASS", counters)


if __name__ == "__main__":
    main()
