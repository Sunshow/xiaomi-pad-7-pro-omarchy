# SPDX-License-Identifier: MIT
"""Independent oracle for the VM and four offline board descriptions."""
from hashlib import sha256
from pathlib import Path
import struct
import subprocess
from tempfile import TemporaryDirectory

from references import KNOWN, properties

BASE = "496329e75edbe398caa6e3026a5a1bb16274fb579dd7998bb5b5c9657a217f70"
PARENT = "/reserved-memory"
GUARD = PARENT + "/original@b6000000"
START = 0xb6ab1000
TARGET = 0xb8000000
N = 22337604


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def edit(data, node, key=None, *values):
    with TemporaryDirectory() as tmp:
        path = Path(tmp)/"fixture.dtb"
        path.write_bytes(data)
        args = ["-c", path, node] if key is None else [
            "-p", "-t", "x", path, node, key, *(format(x, "x") for x in values)]
        subprocess.run(["fdtput", *args], check=True)
        return path.read_bytes()


def pair(data, width):
    for k, value in (("start", START), ("end", START+N)):
        data = edit(data, "/chosen", "linux,initrd-"+k, *([0] if width == 8 else []), value)
    return data


def nodes(data):
    """Keep empty nodes, order and reserve-map checks independent of libfdt."""
    _, _, pos, _, off, _, _, _, _, length = struct.unpack_from(">10I", data)
    check(data[off:off+16] == bytes(16), "reserve map")
    end = pos+length
    stack, seen = [], []
    while pos < end:
        tag, = struct.unpack_from(">I", data, pos)
        pos += 4
        if tag == 1:
            name = data.index(0, pos, end)
            stack.append(data[pos:name].decode("ascii"))
            seen.append("/".join(stack))
            pos = (name+4) & -4
        elif tag == 2:
            stack.pop()
        elif tag == 3:
            pos = (pos + 11 + struct.unpack_from(">I", data, pos)[0]) & -4
        elif tag == 9 and not stack:
            return seen
        elif tag != 4:
            raise ValueError("tag")
    raise ValueError("missing end")


def verify(src, dst):
    before, after = nodes(src), nodes(dst)
    check(GUARD not in before and after.count(GUARD) == 1, "added node")
    check([n for n in after if n != GUARD] == before, "other nodes changed")
    check(src[20:32] == dst[20:32], "version or boot CPU")
    expect, widths = [], []
    for path, key, val in properties(src):
        if path == "/chosen" and key in ("linux,initrd-start", "linux,initrd-end"):
            delta = N if key.endswith("end") else 0
            check(val == (START+delta).to_bytes(len(val), "big"), "old pair")
            widths.append(len(val))
            val = (TARGET+delta).to_bytes(len(val), "big")
        expect.append((path, key, val))
    check(widths in ([4, 4], [8, 8]), "pointer widths")
    got = list(properties(dst))
    check([v for v in got if v[0] != GUARD] == expect, "property mismatch")
    check(sorted((k,v) for p,k,v in got if p == GUARD) ==
          [("no-map", b""), ("reg", struct.pack(">QQ", 0xb6000000, 0x2000000))], "reservation")
    return len(before), len(expect), widths[0]


def reject(data):
    busy = PARENT + "/busy@ba200000"
    yield "pre-existing", edit(data, GUARD, "reg", 0, 0xb6000000, 0, 0x2000000)
    yield "name-only", edit(data, GUARD)
    for i, start in enumerate((0xb2000000, 0xb7fff000, 0xb954d000, 0xba1ff000)):
        yield "collision"+str(i), edit(data, busy, "reg", 0, start, 0, 4096)
    yield "second-tuple", edit(data, busy, "reg", 0, 0xb0000000, 0, 4096, 0, START, 0, 4096)
    yield "wrap", edit(data, busy, "reg", 0xffffffff, 0xfffff000, 0, 4096)
    yield "short-tuple", edit(data, busy, "reg", 0, 0xba200000, 4096)
    yield "bad-cells", edit(data, PARENT, "#size-cells", 1)
    yield "bad-root", edit(data, "/", "#address-cells", 1)
    yield "non-identity", edit(data, PARENT, "ranges", 0, 1, 0)
    yield "parent-disabled", edit(data, PARENT, "status", 0)
    yield "ambiguous", edit(data, PARENT+"@0")
    yield "other-chosen", edit(data, "/chosen@0")
    yield "empty-dynamic", edit(data, PARENT+"/test01", "size", 0, 0)
    yield "both", edit(data, busy, "size", 0, 4096)
    yield "mixed-width", edit(data, "/chosen", "linux,initrd-end", START+N)
    yield "wrong-start", edit(data, "/chosen", "linux,initrd-start", 0, START+4096)
    yield "truncated", data[:-1]
    for node,key,nums in ((busy, "reg", (0,0xba200000,0,4096)),
                          (PARENT, "ranges", ()), ("/chosen", "linux,initrd-start", (0,START))):
        fake = "X"+key[1:]
        tmp = edit(data, node, fake, *nums)
        check(tmp.count(fake.encode()+b"\0") == 1, "alias")
        yield "duplicate-"+key, tmp.replace(fake.encode()+b"\0", key.encode()+b"\0")


def main():
    check(Path("/.dockerenv").is_file() and Path.cwd().name == "guard31", "isolated fixtures only")
    for i, pin in enumerate([BASE, *KNOWN]):
        label = "virt-base" if not i else "merged"+str(i-1)
        raw = Path("host/"+label+".dtb").read_bytes()
        check(sha256(raw).hexdigest() == pin, label)
        for w in (4, 8):
            src = pair(raw, w)
            out = subprocess.run(["./check"], input=src, check=True, stdout=subprocess.PIPE).stdout
            check(out, label+" refused")
            print("PASS", label, "before/after", len(src), len(out),
                  "nodes, properties, width", *verify(src,out))
    for name, data in reject(Path("host/virt-base.dtb").read_bytes()):
        out = subprocess.run(["./check"], input=data, check=True, stdout=subprocess.PIPE).stdout
        check(not out, name+" accepted")
        print("REFUSED", name)


if __name__ == "__main__":
    main()
