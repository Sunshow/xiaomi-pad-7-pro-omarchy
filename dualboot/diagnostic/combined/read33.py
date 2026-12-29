# SPDX-License-Identifier: MIT
"""Read only numeric summaries. No hardware access or boot policy."""
from pathlib import Path
import re
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent.parent/"rehearsal"))
from read32 import decode as previous, require, fields


def decode(lines):
    marker=[s for s in lines if s.startswith(("ramoops: M33 old_console=", "M33 old_console="))]
    old="absent"
    if marker:
        require(len(marker)==1 and re.fullmatch(r"(?:ramoops: )?M33 old_console=0[0137f]",marker[0]),
                "invalid previous-console report")
        old=marker[0][-2:]
    reports=[s for s in lines if s.startswith("M33 ") and s not in marker]
    require(len(reports)==19, "incomplete or repeated #M33 reports")
    cfg,cmd,copy=(int(v,16) for v in fields(reports,
        r"M33 check=([0-9a-f]{16}) args=([0-9a-f]{16}) copy=([0-9a-f]{16})"))
    result=previous(["M32 "+s[4:] for s in reports if not s.startswith("M33 check=")])
    require(not (cfg & ~0x1f07ff or cmd & ~255 or copy & ~2047), "reserved bits")
    probe,geom=fields(reports,r"M33 probe=([0-9a-f]{16}) geometry=([0-9a-f]{4})")
    guard,hw,pair=(int(v,16) for v in fields(reports,r"M33 guard=([0-9a-f]{16}) treecopy=[0-9a-f]{16} "
                                         r"board=([0-9a-f]{16}) paircopy=([0-9a-f]{16})"))
    if cfg or cmd or copy:
        require(int(probe,16)&0x7fff==0x7fff, "missing ownership")
    require((not cfg or cfg&1) and (not cmd or cmd&1), "missing source layout")
    require(bool(copy&32)==(guard&65535==65535 and hw==0x7ff and pair==0xf88), "tree proof")
    allowed=cfg==0x7ff and cmd==7 and copy&63==63
    require(bool(copy&64)==allowed and (not copy&0x780 or allowed), "invalid scratch trial")
    verified=copy==2047 and result[-1]=="copy_and_storage_checks=1"
    if verified:
        for val in (
            "parts trailer=1 vendor=1 stock=1 prefix=1 slotB=1 normal=0 exact=0",
            "gap=2374 cfg=865 zero=1 page=0","args=1437 cmd=0801 cfg=4583",
            "sources status=00 rows=29 seen=0786 nested=0100 known=0080 arrays=0000 storage=03 kinds=0000000ac0000140",
            "sandbox=00 pair=19a11/19a09", "XBC=19a11 cmdextra=11",
            "view=08 zeros=1 rows=29 parents=0100 children=1 pair=19a11/00000"):
            require("M33 "+val in reports, "independent Linux check: "+val.split()[0])
        require(any(s.startswith("M33 tree=0001 line=0001 shape=01 trial=05 ") for s in reports),
                "unexpected source")
    result.append(f"check={cfg:06x} args={cmd:02x} pair_copy={copy:03x} trial={int(allowed)} "
                  f"copy_verified={int(verified)}")
    result.append(f"old_console={old} prior_pattern={int(old=='0f')} (no session identity implied)")
    return result


if __name__=="__main__":
    print(*decode(sys.stdin.read().splitlines()),sep="\n")
