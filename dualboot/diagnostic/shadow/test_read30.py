# SPDX-License-Identifier: MIT
"""Exercise the offline decoder against complete QEMU traces, never live logs."""
from pathlib import Path
import sys
from read30 import decode


def check(value, label):
    if not value:
        raise ValueError(label)


def signals(path):
    return [line[9:] for line in path.read_text().splitlines() if line.startswith("verified M30 ")]


def test(root, partial=False):
    samples = {}
    for group in ("mixed", "general"):
        for path in sorted((root/group).glob("*.log")):
            if partial and "PASS " not in path.read_text():
                continue
            data = signals(path)
            if path.stem in ("bad-packed", "bad-report", "original"):
                check(not any("M30 view=" in line for line in data), path.name)
                continue
            samples[path.stem] = "\n".join(decode(data))
    if not partial:
        check(len(samples) == 41, "incomplete matrix")
    check("unrestricted=1 bounded=1 invalid=0" in samples["dynamic"] and
          "ramdisk-copy=1" in samples["dynamic"], "request collision")
    check("unrestricted=1 bounded=1 invalid=2" in samples["dynbad"] and
          "ramdisk-copy=0" in samples["dynbad"], "malformed request")
    for name in ("super", "ordinary", "ufs", "default", "no-recovery", "no-force"):
        check("view=08 " in samples[name] and "sandbox=00 pair=19a11/19a09" in samples[name], name)
    for name in ("alias-slot", "layer", "other", "contradiction"):
        check("view=08 " in samples[name] and "sandbox=ff pair=00000/00000" in samples[name], name)
    text = "\n".join(signals(root/"mixed/super.log"))
    bad = ["", text+"\n"+text]
    for before, after in [("known=1000", "known=0000"), ("seen=1706", "seen=0706"),
                          ("nested=0100", "nested=8100"), ("rows=29", "rows=51"),
                          ("sandbox=00", "sandbox=ff"), ("19a11/19a09", "19a11/00000"),
                          ("hits=0000", "hits=0001"), ("arrays=0000", "arrays=2000"),
                          ("M30 sources", "M29 sources"), ("M30 banks", "M29 banks"),
                          ("view=08", "view=00"), ("desc=ff0028", "desc=ff0000")]:
        check(before in text, before)
        bad.append(text.replace(before, after))
    for record in bad:
        try:
            decode(record.splitlines())
        except ValueError:
            continue
        raise ValueError("accepted inconsistent report")
    print("PASS", len(samples), "complete traces,", len(bad), "malformed reports rejected")


if __name__ == "__main__":
    test(Path(sys.argv[1]))
