# SPDX-License-Identifier: MIT
"""Check #M34 QEMU evidence without a device, logs with user content or a network."""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from read34 import decode, require


def verify(root):
    expected = {
        "ready": (2047, 255, 255), "crop": (2045, 255, 0), "old": (1983, 255, 0),
        "overlap": (2031, 255, 0), "method": (2047, 253, 0), "uefi": (2047, 239, 0),
        "reusable": (2039, 255, 0), "outside": (2015, 255, 0)
    }
    trials = {name: root / ("pilot" if name == "ready" else "panel") / (name+".log")
              for name in expected}
    for name in ("el1", "a710", "valid33", "cmd33", "control", "original",
                 "bad-report", "bad-packed", "flip-dt", "flip-rd", "inert-crc"):
        trials[name] = root / "controls" / (name+".log")
    trials["el2"] = root / "el2.log"
    for n in range(1,8):
        trials[f"held-{n}"] = root / f"held-{n}.log"
    for name, path in trials.items():
        log = path.read_text()
        require(log.count("PASS ") == 1 and "Traceback" not in log, name)
        if name in ("bad-report", "bad-packed", "original"):
            require("PASS return to menu" in log if name.startswith("bad") else
                    "expected board/virt" in log, name)
            continue
        require("Run /init as init process" in log and "private report cleared" in log, name)
        rows = [s[9:] for s in log.splitlines() if s.startswith("verified M34 ")]
        result = decode(rows)
        require(result[-1] == "rehearsal_complete=" + str(int(name == "ready")), name)
        if name in expected:
            require("original DT and both archives, gap and B trailer byte-identical" in log, name)
            require(tuple(int(v.split()[0].split("=")[1], 16) for v in result[-4:-1]) ==
                    expected[name], name)
        if name.startswith("held-"):
            require("sentinels intact" in log and "target=000 " in result[-2], name)
        if name == "ready":
            good = "\n".join(rows)
    print("PASS", len(trials), "EFI cases, 1 complete synthetic trial")
    row = next(s for s in good.splitlines() if s.startswith("M34 screen="))
    wrong = [good+"\n"+row, good.replace(row, ""), good.replace("M34 ", "M33 "),
             good+"\nM33 check=0", good+"\nramoops: M34 old_console=09"]
    for a,b in [("screen=00000000000007ff","screen=0000000000000fff"),
                ("policy=00000000000000ff","policy=00000000000000fe"),
                ("target=00000000000000ff","target=00000000000000fa"),
                ("target=00000000000000ff","target=0000000000000000"),
                ("check=00000000000007ff","check=00000000000005ff"),
                ("vendor=1","vendor=0"),("storage=03","storage=00")]:
        require(good.count(a)==1,a)
        wrong.append(good.replace(a,b))
    for data in wrong:
        try:
            decode(data.splitlines())
        except ValueError:
            continue
        raise ValueError("bad report accepted")
    print("PASS", len(wrong), "invalid reports rejected")


if __name__ == "__main__":
    verify(Path(sys.argv[1]))
