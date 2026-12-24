# SPDX-License-Identifier: MIT
"""Reproduce #M20's cell counts in static merged board trees, never live data."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
import struct
import sys

KNOWN = [
    "a1acce734c7ebdc81af626c3f8004fb05fb4dfc67a2fac059cbfbdd06ac4ce69",
    "cd2ab744c138f7aaa36c749b5774f822b0843f6794420aefdf8deb577885345e",
    "f81a4b28fd38b251c0940429d5bb5ec66dd45717c73704c8793fb9915be9be46",
    "7a25ccc1bcd2609c4818c937adbbf98747cd7e5683bcf685e82481e4d104334e",
]
WINDOWS = [(0xb68b0000, 0xef5cb), (0xb6ab1000, 0x154d844), (0xc6000000, 0x2000000)]


def properties(blob):
    magic, n, pos, ns, _, version, _, _, nstr, nstruct = struct.unpack_from(">10I", blob)
    limit = pos + nstruct
    if (magic, n, version) != (0xd00dfeed, len(blob), 17) or max(limit, ns+nstr) > n:
        raise ValueError("tree header")
    names, path = blob[ns:ns+nstr], []
    while pos+4 <= limit:
        tag, = struct.unpack_from(">I", blob, pos)
        pos += 4
        if tag == 1:
            end = blob.index(b"\0", pos, limit)
            path.append(blob[pos:end].decode("ascii"))
            pos = (end+4) & -4
        elif tag == 2:
            path.pop()
        elif tag == 3:
            size, no = struct.unpack_from(">II", blob, pos)
            pos += 8
            if not path or pos+size > limit:
                raise ValueError("property bounds")
            name = names[no:names.index(b"\0", no)].decode("ascii")
            yield "/".join(path), name, blob[pos:pos+size]
            pos = (pos+size+3) & -4
        elif tag == 9 and not path:
            return
        elif tag != 4:
            raise ValueError("tree structure")
    raise ValueError("unterminated tree")


def analyze(blob):
    hits = Counter()
    dynamic, fixed = set(), set()
    for path, key, data in properties(blob):
        if path.startswith("/reserved-memory/") and path.count("/") == 2:
            if key == "size":
                dynamic.add(path)
            if key == "reg":
                fixed.add(path)
                for base, span in struct.iter_unpack(">QQ", data):
                    if base < 0xb8000000 and base+span > 0xb6000000:
                        raise ValueError("overlapping fixed reservation")
        if path == "/chosen" and key in ("linux,initrd-start", "linux,initrd-end"):
            continue
        for offset in range(0, len(data)-3, 4):
            value, = struct.unpack_from(">I", data, offset)
            for i, (start, size) in enumerate(WINDOWS):
                if start <= value < start+size:
                    hits[i, path, key, len(data)] += 1
    return hits, dynamic - fixed


if __name__ == "__main__":
    results = []
    for i, pin in enumerate(KNOWN):
        blob = (Path(sys.argv[1])/f"merged{i}.dtb").read_bytes()
        if sha256(blob).hexdigest() != pin:
            raise ValueError("unexpected tree")
        h, d = analyze(blob)
        totals = [sum(n for k, n in h.items() if k[0] == j) for j in range(3)]
        print("variant", i, "cell counts", totals, "dynamic", len(d))
        results.append((h, d))
    unique = set()
    for h, d in results:
        for key, count in sorted(h.items()):
            if (key, count) not in unique:
                print(*key, "hits", count)
                unique.add((key, count))
    print("identical classification", all(r == results[0] for r in results))
    print("dynamic", *sorted(results[0][1]))
