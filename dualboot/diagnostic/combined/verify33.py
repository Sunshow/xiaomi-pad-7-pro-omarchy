# SPDX-License-Identifier: MIT
"""Verify the independent lab outputs and mutated summary controls offline."""
import ast
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from read33 import decode, require

def scan(root):
    sets={}
    for node in ast.parse(Path(__file__).with_name("matrix33.py").read_text()).body:
        if isinstance(node,ast.Assign) and isinstance(node.targets[0],ast.Name) and node.targets[0].id in ("basic","mixed"):
            sets[node.targets[0].id]=ast.literal_eval(node.value)
    require(len(sets["basic"])==10 and len(sets["mixed"])==42, "coverage")
    results={}
    for group,names in sets.items():
        for name in names:
            path=root/"general"/(name+".log") if group=="basic" else root/("extended" if name.endswith("33") else "mixed")/(name+".log")
            repeat=root/"retest"/(name+".log")
            if repeat.exists():
                path=repeat
            log=path.read_text()
            require(log.count("PASS ")==1 and "Traceback" not in log,name)
            if name in ("bad-report","bad-packed","original"):
                require("PASS return to menu" in log if name.startswith("bad") else "expected board/virt" in log,name)
                continue
            if group=="mixed":
                require("original DT and both archives, gap and B trailer byte-identical" in log,name)
            require("private report cleared" in log and "Run /init as init process" in log,name)
            rows=[s[9:] for s in log.splitlines() if s.startswith("verified M33 ")]
            parsed=decode(rows)
            require(parsed[-2].endswith("copy_verified="+str(int(name=="valid33"))),name)
            results[name]=rows
        print("PASS",len(names),group)
    for i in range(1,8):
        log=(root/"controls"/f"held-{i}.log").read_text()
        require(log.count("PASS ")==1 and "sentinels intact" in log,"held")
        parsed=decode([s[9:] for s in log.splitlines() if s.startswith("verified M33 ")])
        require("pair_copy=000 trial=0 copy_verified=0" in parsed[-2],"read after refusal")
    print("PASS 7 occupied subsets")
    summary=(root/"previous.log").read_text().splitlines()
    for name,code in (("match","0f"),("empty","00"),("short","07"),("stale","01")):
        log=(root/("console-"+name+".log")).read_text()
        require(log.count("PASS ")==1 and summary.count(name+" "+code)==1,name)
        require(("prior_pattern=1" in decode(results["valid33"]+["ramoops: M33 old_console="+code])[-1])==(name=="match"),name)
    print("PASS 4 virtual consoles")
    ref="\n".join(results["valid33"])
    row=next(s for s in results["valid33"] if s.startswith("M33 check="))
    wrong=[ref+"\n"+row,ref.replace(row,""),ref.replace("M33 ","M32 "),ref+"\nramoops: M33 old_console=03\nramoops: M33 old_console=01",
           ref+"\nramoops: M33 old_console=0e"]
    for a,b in [("check=00000000000007ff","check=00000000000005ff"),
                ("args=0000000000000007","args=0000000000000027"),("copy=00000000000007ff","copy=00000000000017ff"),
                ("board=00000000000007ff","board=00000000000007f7"),("vendor=1","vendor=0"),
                ("cmdextra=11","cmdextra=14"),("storage=03","storage=00"),("line=0001","line=0003")]:
        require(ref.count(a)==1,a)
        wrong.append(ref.replace(a,b))
    for case in wrong:
        try:
            decode(case.splitlines())
        except ValueError:
            continue
        raise ValueError("damaged observation accepted")
    print("PASS",len(wrong),"malformed replay controls")
if __name__=="__main__":
    scan(Path(sys.argv[1]))
