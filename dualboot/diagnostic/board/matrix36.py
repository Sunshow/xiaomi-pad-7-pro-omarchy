# SPDX-License-Identifier: MIT
"""QEMU EFI controls. A real pair of backup archives never leaves stdin and the isolated lab."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
from pathlib import Path
import subprocess
import sys

basic=("el1","el2","a710","control","original","bad-packed","bad-report","flip-dt","flip-rd","inert-crc")
mixed=("full32","narrow32","badend32","nohost32","unlink32","offline32","tree","redirect","both",
       "inside","charger","dupslot","dupparent","dupunknown","default","contradiction","hwdepth",
       "profile31","moved31","quoted1","ignored","dynamic","dynbad","layer","other","gap","slothazard",
       "ordinary","super","alias-slot","broken","comment","bare","line","cmd33",
       "stale33","valid33","wrong33","inactive33","mixed33","repeat33","empty33")
lab=sys.argv[1]
dest=Path(sys.argv[2])
cases=sys.argv[3:]
if not cases or not set(cases)<=set(basic+mixed) or len(cases)!=len(set(cases)):
    raise ValueError("cases")
dest.mkdir()
data=b""
if any(label in mixed for label in cases):
    p=Path("inputs/slot_b")
    b=(p/"vendor_boot_b.img").read_bytes()
    g=(p/"init_boot_b.img").read_bytes()
    if (hashlib.sha256(b).hexdigest()!="bf06c9aa55fd4a6be78600e1f05c7885e798a9b4b88e128f0b65f374a82b08d0"
        or hashlib.sha256(g).hexdigest()!="36013d30ee63f765d06903e29beadb8d3c440fed6d649bdc4c84f529c39731a4"):
        raise ValueError("backup")
    off=sum((v+4095)//4096*4096 for v in (2128,20026575,1885033,108))
    data=b[4096:4096+20026575]+g[4096:4096+2307770]+b[off:off+205]


def run(name):
    cmd=["docker","exec","-i","-w", lab,"muyu-console-lab","python3","-Bu"]
    cmd+=["mixed36.py",name] if name in mixed else ["handoff_m36.py",name,"v-"+name]
    file=dest/(name+".log")
    with file.open("xb") as f:
        res=subprocess.run(cmd,input=data if name in mixed else b"",stdout=f,stderr=subprocess.STDOUT,timeout=150)
    log=file.read_text(errors="replace")
    ok=res.returncode==0 and log.count("PASS ")==1 and "Traceback" not in log
    if name in mixed:
        ok=ok and all(v in log for v in ("private report cleared","original DT and both archives, gap and B trailer byte-identical",
               "verified M36 ids=", "verified M36 platform=", "verified M36 screen=", "verified M36 check=", "verified M36 guard=", "verified M36 tree=", "verified M36 probe=00000000007fffff",
               "verified M36 sources", "verified M36 sandbox", "Run /init as init process"))
        ok=ok and ("combined 0x7ff 0x7 0x7ff\n" in log)==(name=="valid33")
    print(name, "OK" if ok else "FAIL", [s for s in log.splitlines() if s.startswith(
        ("board ", "coverage ", "screen ", "combined ", "PASS ", "ValueError", "AssertionError"))],flush=True)
    return ok


with ThreadPoolExecutor(max_workers=2) as pool:
    results=list(pool.map(run,cases))
print("total",sum(results),len(results))
if not all(results):
    sys.exit(1)
