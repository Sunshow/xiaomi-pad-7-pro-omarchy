# SPDX-License-Identifier: MIT
"""Replay #M36's EFI and diskless GKI results. No device access."""
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from read36 import decode, require


def corruptions(good):
    row = next(s for s in good.splitlines() if s.startswith("M36 ids="))
    wrong = [good+"\n"+row, good.replace(row, ""), good+"\nM35 screen=0",
             good+"\nramoops: M35 old_console=09"]
    for a, b in [
        ("ids=000000000f007f7f", "ids=000000000f007f7b"),
        ("ids=000000000f007f7f", "ids=000000000f007b7f"),
        ("widths=0020040808202531", "widths=0020040808202530"),
        ("attr=0000000000000008", "attr=0000000000000004"),
        ("attr=0000000000000008", "attr=8000000000000008"),
        ("stage=000000000000007f", "stage=000000000000003f"),
        ("platform=0000000000000000", "platform=00000000000000fd"),
        ("coverage=2b00020002010023", "coverage=2aff020002010023"),
        ("coverage=2b00020002010023", "coverage=2b00020002010033"),
        ("coverage=2b00020002010023", "coverage=2b00030002010023"),
        ("policy=00000000000000ff", "policy=00000000000000fd"),
        ("plan=000000000000003d", "plan=000000000000003f"),
        ("target=00000000000000ff", "target=0000000000000000"),
        ("vendor=1", "vendor=0"), ("storage=03", "storage=00")]:
        require(good.count(a) == 1, a)
        wrong.append(good.replace(a, b))
    for data in wrong:
        try:
            decode(data.splitlines())
        except ValueError:
            continue
        raise ValueError("damaged record accepted")
    print("PASS rejected", len(wrong), "malformed reports")
    for mask, name in [(0x1000,"WP"), (0x2000,"RP"), (0x20000,"RO"), (1<<63,"runtime")]:
        data = good.replace("attr=0000000000000008", f"attr={mask|8:016x}")
        data = data.replace("efi_view=000000812b000225", "efi_view=000000812b00022d")
        require(name+"=1" in decode(data.splitlines())[-2], name)
    print("PASS four EFI protection flags")


def verify(root):
    cases = {
        "shape": ["zero", "adjacent", "hole"],
        "reject": ["collision", "partial", "otherid", "missing", "base", "wrongmethod"],
        "controls": ["valid33", "cmd33", "bad-report", "bad-packed", "control", "original",
                     "el1", "el2", "a710", "flip-dt", "flip-rd", "inert-crc"],
        "blocked": ["held-"+str(i) for i in range(1, 8)]}
    layouts = {"adjacent":"adjacent", "hole":"exact-hole", "collision":"overlap", "partial":"gap"}
    for group, names in cases.items():
        for name in names:
            text = (root/"review"/group/(name+".log")).read_text()
            require(text.count("PASS ") == 1 and "Traceback" not in text, name)
            if name in ("original", "bad-packed", "bad-report"):
                require("PASS return to menu" in text if name.startswith("bad") else
                        "expected board/virt" in text, name)
                continue
            require("private report cleared" in text and "Run /init as init process" in text, name)
            if group == "blocked":
                require("sentinels intact" in text, name)
            if group in ("shape", "reject") or name in ("valid33", "cmd33"):
                require("original DT and both archives, gap and B trailer byte-identical" in text, name)
            rows = [s[9:] for s in text.splitlines() if s.startswith("verified M36 ")]
            res = decode(rows)
            require(res[-1].endswith("copy_trial_complete="+str(int(group=="shape"))), name)
            if group in ("shape", "reject"):
                require("layout="+layouts.get(name, "single")+" " in res[-5] and
                        "pages=11008 " in res[-4], name)
                require(("cliffsp_282=1" in res[-6]) == (name=="base"), name)
                exact = name not in ("base","missing","otherid")
                require(res[-1].startswith("board_exact="+str(int(exact))+" "), name)
                require("target="+("ff" if group=="shape" else "00") in res[-7], name)
                if name == "zero":
                    require("zero=1 " in res[-5], name)
            if name == "adjacent":
                corruptions("\n".join(rows))
        print("PASS", group, len(names))
    for name, rc in {"full":"1 display=0", "split":"1 display=0", "hole":"1 display=0",
                     "b":"0 display=2", "conflict":"0 display=2", "no-view":"1 display=5"}.items():
        text = (root/"gki"/(name+"-serial")).read_text()
        total = 3101696 if name=="hole" else 3145728
        require(re.search(r"Memory: \d+K/"+str(total)+"K available", text) and
                text.count("DISKLESS36 ") == text.count("Restarting system") == 1 and
                "DISKLESS36 input="+rc+"\n" in text and
                not any(s in text for s in ("Kernel panic", "unpacking failed", "WARNING: CPU")), name)
    print("PASS six diskless GKI boots and resets")


if __name__ == "__main__":
    verify(Path(sys.argv[1]))
