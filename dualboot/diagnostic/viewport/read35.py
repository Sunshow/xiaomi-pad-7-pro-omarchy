# SPDX-License-Identifier: MIT
"""Decode numeric reports. No permission to execute an image or write the display."""
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "combined"))
from read33 import decode as previous, fields, require


def decode(lines):
    records = [s for s in lines if s.startswith(("M35 ", "ramoops: M35 "))]
    require(not any(re.match(r"^(?:ramoops: )?M\d+ ", s) and s not in records for s in lines),
            "mixed build reports")
    ident, mem, efi, plan = (int(v, 16) for v in fields(records,
        r"M35 platform=([0-9a-f]{16}) coverage=([0-9a-f]{16}) efi_view=([0-9a-f]{16}) plan=([0-9a-f]{16})"))
    screen, policy, target = (int(v, 16) for v in fields(records,
        r"M35 screen=([0-9a-f]{16}) policy=([0-9a-f]{16}) target=([0-9a-f]{16})"))
    result = previous([s.replace("M35 ", "M33 ", 1) for s in records if
                       not s.startswith(("M35 screen=", "M35 platform="))])
    probe, _ = fields(records, r"M35 probe=([0-9a-f]{16}) geometry=([0-9a-f]{4})")
    guard, = fields(records, r"M35 guard=([0-9a-f]{16}) treecopy=[0-9a-f]{16} board=[0-9a-f]{16} paircopy=[0-9a-f]{16}")
    copy, = fields(records, r"M35 check=[0-9a-f]{16} args=[0-9a-f]{16} copy=([0-9a-f]{16})")
    flags, nodes, rows, blank, used, pages = (mem & 65535, (mem>>16)&255, (mem>>24)&255,
                                            (mem>>32)&255, (mem>>40)&255, mem>>48)
    eflags, hits, epages, types = efi & 255, (efi>>8)&255, (efi>>16)&65535, efi>>32
    require(not (ident>>8 or screen>>11 or policy>>8 or plan>>6 or eflags>>6 or flags>>15),
            "reserved fields")
    require(not (screen or policy or target or ident or mem or efi or plan)
            or int(probe, 16) & 0x7fff == 0x7fff, "unexpected read")
    require(not (screen & 0x600) or screen & 0x100, "missing GOP")
    require(not efi or eflags & 1, "invalid EFI summary")
    require(bool(hits) == bool(epages) == bool(types), "EFI page count")
    require(not (eflags & 2) or epages>=0x2b00 and eflags & 4, "invalid EFI extent")
    require(not (eflags & 4) or epages>=2048, "invalid viewport")
    require(not (flags & 2) or (flags & 1 and 1<=nodes<=64 and nodes<=rows+blank<=64 and
            used<=rows and pages<=0x2b00 and bool(flags&64)==(not used)), "invalid coverage")
    full = bool(flags & 32)
    hole = bool(flags & 16)
    require(not full or (used and pages==0x2b00 and not flags&0xff00), "bad continuity")
    require(not hole or (flags&95==95 and not used and not pages), "bad excluded region")
    require(not ident&1 or (ident&128 and not ident&2), "unexpected identity")
    identity = ident & 0xbb == 0xb9
    matched = flags & 3 == 3 and not flags&0xff00 and (full or hole)
    scratch = int(guard,16)&0xffff==0xffff and int(copy,16)==2047
    expected = (1 | int(identity)<<1 | int(matched)<<2 | int(screen & 0x5f == 0x5f)<<3 |
                int(policy == 255)<<4 | int(scratch)<<5) if int(guard,16)&1 else 0
    require(plan==expected, "inconsistent plan")
    require(bool(target)==(plan==63) and target in (0,1,3,7,15,31,63,127,159,191,255),
            "inconsistent scratch trial")
    shape = ("exact-hole" if hole else "adjacent" if full and used>1 else "single" if full else
             "overlap" if flags&0x2000 else "gap" if flags&0x4000 else "other")
    result.append(f"screen={screen:03x} policy={policy:02x} target={target:02x} plan={plan:02x}")
    result.append(f"platform={ident:02x} cliffsp_282={int(identity)} model_match={ident>>2&1} board_zero={ident>>6&1}")
    result.append(f"coverage={flags:04x} layout={shape} nodes={nodes} rows={rows} zero={blank} intersect={used} pages={pages}")
    result.append(f"efi_view={eflags:02x} entries={hits} pages={epages} types={types:08x}")
    result.append("copy_trial_complete="+str(int(target==255 and screen>>8==7 and result[-6].endswith("copy_verified=1"))))
    return result


if __name__=="__main__":
    print(*decode(sys.stdin.read().splitlines()),sep="\n")
