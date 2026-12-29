# SPDX-License-Identifier: MIT
"""Read numeric #M31 reports only, with no device or boot interfaces."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent/"shadow"))
from read30 import decode as previous, fields


def require(ok, why):
    if not ok:
        raise ValueError(why)


def placement(state):
    require(0 < state < 1 << 58 and not state & 0xff800000, "unassigned bits")
    if state < 63:
        require(state in (1, 3, 7, 15, 23, 31), "invalid short observation")
        return f"placement={state:016x} skipped before allocation"
    require(state & 63 == 63, "unverified inputs")
    owned = (state >> 6) & 7
    cleared = (state >> 16) & 7
    freed = (state >> 19) & 7
    states = [state >> i & 255 for i in (32, 40, 48)]
    for i, rc in enumerate(states):
        if owned & (1 << i):
            require(not rc, "ownership and error")
    require(not (cleared | freed) & ~owned, "cleanup without ownership")
    require(not state & (1 << 57) or state & (1 << 56), "unexpected free error")
    if owned != 7:
        require(not state & 0xfe00, "payload access after refused allocation")
    if not state & 512:
        require(not state & 0xfc00, "missing map check")
    if not state & 1024:
        require(not state & 0x1800, "missing decompressor state")
    return (f"placement={state:016x} acquired={owned:x} cleared={cleared:x} released={freed:x} "
            f"EFI={states[0]:02x}/{states[1]:02x}/{states[2]:02x} complete={int(state == 0x7fffff)}")


def decode(lines):
    records = [v for v in lines if v.startswith("M31 ")]
    result = previous(["M30 "+v[4:] for v in records])
    p, g = fields(records, r"M31 probe=([0-9a-f]{16}) geometry=([0-9a-f]{4})")
    mask = int(g, 16)
    require(mask < 8192, "geometry high bits")
    counts, requested = fields(records, r"M31 banks masks=[0-9a-f]{1,5} counts=([0-9a-f]{16}) "
                               r"declared=[0-9a-f]{1,16} requested=([0-9a-f]{1,16})")
    dynamic = int(counts, 16) >> 32 & 65535
    matched = bin(mask & 4095).count("1")
    require(matched <= dynamic and bool(mask & 4096) == (dynamic > matched), "geometry counts")
    if mask == 4095:
        require(int(requested,16) == 423628800, "geometry total")
        require(any(v == "M31 dynamic-ranges counts=00000000000c0000 flags=00000001000b0001 "
                    "free=0 hits=000b000b000b000b align=400000 largest=a400000" for v in records),
                "geometry aggregate")
    result.append(placement(int(p, 16)))
    result.append(f"geometry={g} matched={matched}/{dynamic} complete={int(mask==4095)}")
    return result


if __name__ == "__main__":
    print(*decode(sys.stdin.read().splitlines()), sep="\n")
