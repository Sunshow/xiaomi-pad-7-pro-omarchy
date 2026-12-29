# SPDX-License-Identifier: MIT
"""Check stored QEMU runs, including 7 partial allocations and bad reports."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from read32 import decode, require


def check(root):
    obs = {}
    for sub, n in (("general", 10), ("mixed", 47)):
        paths = list((root/sub).glob("*.log"))
        require(len(paths) == n, sub)
        for p in paths:
            log = p.read_text()
            require(log.count("PASS ") == 1 and "Traceback" not in log, p.name)
            if p.stem in ("bad-report", "bad-packed", "original"):
                continue
            if sub == "mixed":
                require("original DT and both archives, gap and B trailer byte-identical" in log, p.name)
            lines = [s[9:] for s in log.splitlines() if s.startswith("verified M32 ")]
            decoded = decode(lines)
            ok = p.stem not in ("control", "inert-crc", "flip-dt", "flip-rd")
            require(decoded[-6].endswith("complete=1") == ok, "placement "+p.name)
            matched = p.stem in ("profile31", "reverse31") or p.stem.endswith("32")
            require(decoded[-5].endswith("complete=1") == matched, "geometry "+p.name)
            require(decoded[-1] == f"copy_and_storage_checks={int(p.stem == 'full32')}", p.name)
            obs[p.stem] = "\n".join(lines)
    require(len(obs) == 54, "matrix")
    for i in range(1, 8):
        log = (root/f"blocked-{i}/run.log").read_text()
        require("sentinels intact" in log and log.count("PASS ") == 1, "sentinel")
        out = decode([s[9:] for s in log.splitlines() if s.startswith("verified M32 ")])
        require(out[-6].endswith("complete=0") and out[-4].startswith("guard=00000 "), "blocked")
    ref = obs["full32"]
    head = next(s for s in ref.splitlines() if s.startswith("M32 guard="))
    bad = [ref+"\n"+head, ref.replace(head, ""), ref.replace("M32 ", "M31 ")]
    for old, new in [
        ("geometry=0fff", "geometry=ffff"), ("geometry=0fff", "geometry=0ffe"),
        ("geometry=0fff", "geometry=1fff"), ("requested=19401000", "requested=19401001"),
        ("align=400000", "align=200000"), ("hits=000b000b000b000b", "hits=000b000b000b000a"),
        ("checked=1 DT=1 RD=1", "checked=1 DT=0 RD=1"), ("reserved=2000000", "reserved=1000000"),
        ("masks=63", "masks=61"), ("known=0080", "known=0000"),
        ("pair=19a11/19a09", "pair=19a11/19a11"),
    ]:
        require(ref.count(old) == 1, old)
        bad.append(ref.replace(old, new))
    for key, values in {
        "probe": [0, 2, 8, 16, 0x80, 1 << 30, 1 << 59, 0x7ffffe, 0x7fff7f, 0x7ffbff,
                  0x7ffdff, 0x1007fffff, 0x2000000007fffff, 0x3],
        "guard": [0, 0x10000, 0x20000, 0x1dfff, 0x1fffe, 0x1efff, 0x1f7ff],
        "board": [0x800, 0x7fd, 0x7fe],
        "treecopy": [0, 39, 0x200001],
        "paircopy": [0x1000, 0x788, 0xf44, 0xf48, 0xf76, 0xeff],
    }.items():
        old = next(s for s in ref.split() if s.startswith(key+"="))
        for value in values:
            bad.append(ref.replace(old, f"{key}={value:016x}"))
    for item in bad:
        try:
            decode(item.splitlines())
        except ValueError:
            continue
        raise ValueError("malformed report accepted")
    print("PASS", len(obs), "VM reports,", len(bad), "rejections, 7 VM allocation conflicts")


if __name__ == "__main__":
    check(Path(sys.argv[1]))
