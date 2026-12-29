# SPDX-License-Identifier: MIT
"""Recheck the 12 RAM/44 virtual console routes. No hardware access."""
from pathlib import Path
import re
import sys

ERRORS = {
    "tablet":"4304", "damage":"4303", "profile":"4323", "bad-archive":"4305",
    "bad-signature":"432E", "duplicate":"4329", "no-orange":"4329",
}
CASES = ("default","select","cancel","navigation","bad-option",*ERRORS)
MENU = "picker 3200x2136 timeout "
SELECT = ["selected 4","confirm 4"]


def require(ok,msg):
    if not ok:
        raise ValueError(msg)


def events(case):
    if case=="bad-option":
        return []
    steps=[MENU+"15"]
    if case=="default":
        return steps+["start 0"]
    if case=="navigation":
        steps.extend(f"selected {i}" for i in (3,2,1,4,0))
    steps.extend(SELECT)
    if case in ("cancel","navigation"):
        return steps+["cancel storage","selected 0","start 0"]
    steps.append("start 4")
    if case=="select":
        return steps
    code=ERRORS[case]
    size=57713152 if case=="tablet" else 57698816
    steps.extend([f"StartImage: 0000{code} ({code}) Read: Success / {size}",MENU+"0"])
    return steps if case=="tablet" else steps+["start 0"]


def check(case,log):
    require(log.count("UNIXNU: config: 5 entries")==1 and
            all(s not in log for s in ("Kernel panic","init: init first stage","Initramfs unpacking failed")),
            case+" environment")
    expect=events(case)
    require(re.findall("^UNIXNU: muyu: (.*)$",log,re.M)==expect,case+" sequence")
    entries=re.findall("^UNIXNU: boot: entry '([^']+)'",log,re.M)
    require(entries==[{"start 4":"storage43","start 0":"omarchy"}[s] for s in expect if s.startswith("start ")],
            case+" targets")
    require(log.count("UNIXNU: boot: starting ")==len(entries),case+" dispatch")
    require(log.count("Linux version 6.1.75-android14")==int(case=="select"),case+" GKI")
    if case=="select":
        at=0
        for token in ("Linux version 6.1.75-android14","Load bootconfig: 1022 bytes",
                      "Run /init as init process","STORAGE43 input=1 display=0 code=410 index=46 providers=0 ufs=0 pages=0 errno=0",
                      "reboot: Restarting system"):
            require(log.count(token)==1 and token in log[at:],token)
            at=log.index(token,at)+len(token)
    else:
        require("STORAGE43 " not in log and "Load bootconfig:" not in log,case+" unexpected test")


def test(d):
    rejected=0
    for name in CASES:
        path=d/name/"serial.log"
        require(path.is_file() and not path.is_symlink(),name)
        log=path.read_text()
        check(name,log)
        for i,line in enumerate(log.splitlines(keepends=True)):
            if not line.startswith(("UNIXNU: muyu: ","UNIXNU: boot: entry ","STORAGE43 ")):
                continue
            parts=log.splitlines(keepends=True)
            for n in (0,2):
                altered="".join(parts[:i]+[line]*n+parts[i+1:])
                try:
                    check(name,altered)
                except ValueError:
                    rejected+=1
                else:
                    raise ValueError("accepted missing or duplicate event",name,line)
        for altered in ("init: init first stage started!","Kernel panic","UNIXNU: muyu: start 0"):
            try:
                check(name,log+"\n"+altered+"\n")
            except ValueError:
                rejected+=1
            else:
                raise ValueError("unexpected extra event",name,altered)
    print("PASS",len(CASES),"simulated routes and",rejected,"negative controls")


if __name__=="__main__":
    require(len(sys.argv)==2,"usage: verify.py saved-vm-directory")
    test(Path(sys.argv[1]))
