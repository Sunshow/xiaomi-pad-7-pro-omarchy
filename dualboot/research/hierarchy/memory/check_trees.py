# SPDX-License-Identifier: MIT
"""Read only four pinned reference trees. Emit no board DT or node names."""
from hashlib import sha256
from pathlib import Path
import json
import struct
import sys
from references import KNOWN, properties

WINDOWS = ((0xb2000000, 0xb42d0000), (0xb6000000, 0xb8000000),
           (0xb8000000, 0xb954e000), (0xba000000, 0xba200000))


def check(ok, why):
    if not ok:
        raise ValueError(why)


def read(data):
    nodes = {}
    for path, key, value in properties(data):
        if path.count("/") == 2 and path.startswith("/reserved-memory/"):
            node = nodes.setdefault(path, {})
            check(key not in node, "duplicate property")
            node[key] = value
    results = []
    for props in nodes.values():
        if props.get("status", b"okay\0") not in (b"ok\0", b"okay\0"):
            continue
        if "reg" in props or "size" not in props:
            continue
        n, = struct.unpack(">Q", props["size"])
        align, = struct.unpack(">Q", props.get("alignment", bytes(7) + b"\1"))
        flags = [int(k in props) for k in ("no-map", "reusable", "linux,cma-default")]
        lo, length = struct.unpack(">QQ", props["alloc-ranges"])
        check(align > 0 and not align & (align-1) and n > 0 and
              n <= length and lo + length < 1 << 64, "geometry")
        results.append((n, align, lo, length, *flags))
    return results


def main(root):
    original = None
    for i, digest in enumerate(KNOWN):
        data = (root/f"merged{i}.dtb").read_bytes()
        check(sha256(data).hexdigest() == digest, "board tree")
        rows = read(data)
        check(original is None or original == rows, "different board variants")
        check(len(rows) == 12 and sum(r[0] for r in rows) == 423628800, "size")
        check(max(r[0] for r in rows) == 0xa400000 and max(r[1] for r in rows) == 0x400000, "max")
        check([sum(r[j] for r in rows) for j in (4, 5, 6)] == [1, 11, 1], "attributes")
        for begin, end in WINDOWS:
            check(sum(lo < end and lo + length > begin for _, _, lo, length, *_ in rows) == 11,
                  "observed allocation bounds")
        original = rows
    print(json.dumps(original, separators=(",", ":")))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
