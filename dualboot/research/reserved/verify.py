# SPDX-License-Identifier: MIT
"""Re-read synthetic serial logs and cross-check QMP observations offline."""
from hashlib import sha256
from pathlib import Path
import re
import sys


def need(test, why):
    if not test:
        raise ValueError(why)


def sequence(text, *values):
    off = 0
    for value in values:
        off = text.index(value, off) + len(value)


def intervals(text):
    matches = re.findall(r"OF: reserved mem: (0x[0-9a-f]+)\.\.(0x[0-9a-f]+) .+ test(\d\d)$",
                         text, re.M)
    need(len(matches) == 12 and sorted(int(m[2]) for m in matches) == list(range(12)), "allocations")
    spans = sorted((int(a, 16), int(b, 16)+1, i) for a,b,i in matches)
    need(sum(b-a for a,b,_ in spans) == 423628800, "total")
    common = []
    prev = 0
    for a,b,i in spans:
        need(prev <= a < b, "overlap")
        prev = b
        for x,y in [(0xb2000000,0xb42d0000),(0xb8000000,0xb954e000),
                    (0xba000000,0xba200000),(0xe3940000,0xe5441000)]:
            need(b <= x or a >= y, "kernel, destination, display")
        if a < 0xb8000000 and b > 0xb6000000:
            common.append((max(a,0xb6000000),min(b,0xb8000000),i))
    return common


def review(root):
    before = None
    for case in ("reset", "guest", "early", "control", "collision", "capacity", "wrong-pair", "post-copy", "fitted"):
        fit = case == "fitted"
        wd = root/"display/fitted" if fit else root/"menu"/case/"dual/result"
        log = ((wd if fit else root)/(case+".log")).read_text()
        text = (wd/"serial.log").read_text(errors="replace")
        for err in ("Kernel panic", "WARNING: CPU", "OVERLAP DETECTED", "unpacking failed"):
            need(err not in text, (case, err))
        need("Traceback" not in log, case)
        sequence(text, "picker 3200x2136 timeout 15", "confirm 4", "start 4", "B fixture verified",
                 "separate A input", "22336719 prefix bytes equal")
        if case != "control":
            sequence(log, "observed muyu: start 0", "PASS #M30 retained 192 B", "confirmed #M30 banner, notes, /init",
                     "-> menu -> #M30 /init")
        if case in ("reset","guest","early","control"):
            sequence(log, "PASS full B window", "QMP verified arm64 Image", "observed Load bootconfig: 865 bytes")
            sequence(text, "vm: arm64 Image handoff", "Load bootconfig: 865 bytes")
            need(("vm: target verified, guard inserted" in text) == (case != "control"), case)
            if case != "control":
                need(text.count("muyu: picker 3200x2136 timeout 15")==2, "timer")
                need((wd/"default.png").read_bytes() == (wd/"again.png").read_bytes(), "menu pixels")
            if case == "early":
                need("MUYU-STAGE" not in text and "PASS bootconfig reached, B intact" in log, "early")
            else:
                need("cfg=a early=a later=a current=a active=b sources=1" in text, "A source")
                hits = intervals(text)
                if case == "control":
                    need(hits == [(0xb6000000,0xb7000000,"05"), (0xb7000000,0xb8000000,"10")], "control")
                    need("original@b6000000" not in text and
                         "Control bytes unchanged at PID 1: True tree True ramdisk True" in log, "control bytes")
                else:
                    need(not hits and text.count("nomap non-reusable original@b6000000") == 1, "no-map")
                    if case == "guest":
                        sequence(text, "MUYU-LAB guest restart", "Restarting system", "timeout 15")
                    else:
                        need("original B preserved through PID 1" in log, "B")
        else:
            fault = "collision" if fit else case
            sequence(text, "native reservations released", fault+", input B intact and all three ranges reclaimed",
                     "scratch released", "StartImage: Compromised Data (21) Read: Success / 515584",
                     "picker 3200x2136 timeout 0", "start 0")
            need("vm: arm64 Image handoff" not in text and "MUYU-STAGE" not in text, "no Android")
            if case == "collision":
                before = wd
            if fit:
                for name in ("android","default","confirm"):
                    need((wd/(name+".png")).read_bytes() == (before/(name+".png")).read_bytes(), name)
                need(sha256((wd/"failed.png").read_bytes()).hexdigest() ==
                     "e7d407d9a7ba87e0932010185b562b986c982047b31b07cbb45f6b4a7c5007a9", "new error frame")
        print("PASS", case)
    print("3 returns, 4 refusals, 1 unprotected observation, 1 display regression")


if __name__ == "__main__":
    review(Path(sys.argv[1]))
