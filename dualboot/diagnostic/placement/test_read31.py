# SPDX-License-Identifier: MIT
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from read31 import decode, placement, require


def check(root):
    observations = {}
    for group in ("general","mixed"):
        for p in sorted((root/group).glob("*.log")):
            log = p.read_text()
            require(log.count("PASS ")==1 and "Traceback" not in log, "incomplete "+p.name)
            if p.stem in ("bad-report","bad-packed","original"):
                continue
            data = [line[9:] for line in log.splitlines() if line.startswith("verified M31 ")]
            rows = decode(data)
            ok = p.stem not in ("control", "inert-crc", "flip-dt", "flip-rd")
            require(rows[-2].endswith("complete=1") == ok, p.name+" placement")
            require(rows[-1].endswith("complete=1") == (p.stem in ("profile31", "reverse31")), p.name)
            observations[p.stem] = "\n".join(data)
    require(len(observations)==48, "incomplete matrix")
    ref=observations["profile31"]
    found = [s for s in ref.splitlines() if s.startswith("M31 probe=")][0]
    bad = [ref+"\n"+found, ref.replace(found,""), ref.replace("geometry=0fff","geometry=ffff"),
           ref.replace("geometry=0fff","geometry=0ffe"), ref.replace("geometry=0fff","geometry=1fff"),
           ref.replace("requested=19401000","requested=19401001"), ref.replace("align=400000","align=200000"),
           ref.replace("hits=000b000b000b000b","hits=000b000b000b000a"), ref.replace("M31 ", "M30 ")]
    for n in (0,2,8,16,0x80,1<<30,1<<59,0x7ffffe,0x7fff7f,0x7ffbff,0x7ffdff,0x1007fffff,
              0x2000000007fffff):
        bad.append(ref.replace("probe=00000000007fffff",f"probe={n:016x}"))
    for item in bad:
        try:
            decode(item.splitlines())
        except ValueError:
            continue
        raise ValueError("malformed report accepted")
    for mask in range(7):
        state = 63 | mask << 6 | mask << 16 | mask << 19 | 1 << 22
        for i in range(3):
            if not mask & (1<<i):
                state |= 14 << (32+8*i)
        require(placement(state).endswith("complete=0"), "partial success")
    print("PASS 48 VM reports,",len(bad),"rejections, 7 partial allocations")


if __name__ == "__main__":
    check(Path(sys.argv[1]))
