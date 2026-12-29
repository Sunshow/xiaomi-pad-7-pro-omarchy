# SPDX-License-Identifier: MIT
"""Replay #M35's isolated virtual cases and check the decoder independently."""
from pathlib import Path
import sys
import re
sys.path.insert(0, str(Path(__file__).resolve().parent))
from read35 import decode, require


def verify(root):
    path=root/"review"
    cases={"shape": ["whole", "adjacent", "hole"],
           "reject": ["collision", "partial", "otherid", "wrongmethod"],
           "controls": ["valid33", "cmd33", "bad-report", "bad-packed", "control", "original",
                        "el1", "el2", "a710", "flip-dt", "flip-rd", "inert-crc"],
           "blocked": ["held-"+str(i) for i in range(1,8)]}
    expected={"whole":"single","adjacent":"adjacent","hole":"exact-hole",
              "collision":"overlap","partial":"gap","otherid":"single","wrongmethod":"single"}
    for group, names in cases.items():
        for name in names:
            text=(path/group/(name+".log")).read_text()
            require(text.count("PASS ")==1 and "Traceback" not in text,name)
            if name in ("original","bad-packed","bad-report"):
                require("PASS return to menu" in text if name.startswith("bad") else
                        "expected board/virt" in text,name)
                continue
            require("private report cleared" in text and "Run /init as init process" in text,name)
            if group=="blocked":
                require("sentinels intact" in text,name)
            if name in expected or name in ("valid33","cmd33"):
                require("original DT and both archives, gap and B trailer byte-identical" in text,name)
            rows=[s[9:] for s in text.splitlines() if s.startswith("verified M35 ")]
            res=decode(rows)
            require(res[-1]=="copy_trial_complete="+str(int(group=="shape")),name)
            if name in expected:
                require("layout="+expected[name]+" " in res[-3] and "pages=11008 " in res[-2],name)
                require(("cliffsp_282=1" in res[-4])==(name!="otherid"),name)
            if name=="adjacent":
                good="\n".join(rows)
        print("PASS",group,len(names))
    row=next(s for s in good.splitlines() if s.startswith("M35 platform="))
    wrong=[good+"\n"+row,good.replace(row,""),good+"\nM34 screen=0",good+"\nramoops: M35 old_console=09"]
    for a,b in [("platform=00000000000000fd","platform=00000000000000ed"),
                ("coverage=2b00020002010023","coverage=2aff020002010023"),
                ("coverage=2b00020002010023","coverage=2b00020002010033"),
                ("coverage=2b00020002010023","coverage=2b00030002010023"),
                ("policy=00000000000000ff","policy=00000000000000fd"),
                ("plan=000000000000003f","plan=000000000000003b"),
                ("target=00000000000000ff","target=0000000000000000"),
                ("vendor=1","vendor=0"),("storage=03","storage=00")]:
        require(good.count(a)==1,a)
        wrong.append(good.replace(a,b))
    for data in wrong:
        try:
            decode(data.splitlines())
        except ValueError:
            continue
        raise ValueError("damaged record accepted")
    print("PASS rejected",len(wrong),"malformed reports")
    for case,total in [("full",3145728),("split",3145728),("hole",3101696)]:
        text=(root/"gki"/(case+"-serial")).read_text()
        require(re.search(r"Memory: \d+K/"+str(total)+"K available",text) and
                all(t in text for t in ("MUYU VIEW rc=0 reset=auto","Restarting system",
                    "cfg=a early=a later=a current=a active=b sources=1")),case)
    print("PASS three independent GKI memory layouts")


if __name__ == "__main__":
    verify(Path(sys.argv[1]))
