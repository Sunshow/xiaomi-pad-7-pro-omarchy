# SPDX-License-Identifier: MIT
"""Create the offline #M12 initramfs with two changes to the #11 cpio."""
import hashlib
import lzma
from pathlib import Path
import subprocess


def require(ok, why):
    if not ok:
        raise ValueError(why)


def checked(data, digest):
    require(hashlib.sha256(data).hexdigest() == digest, "unexpected input")
    return data


def records(buf):
    """Read the pinned newc archive without extracting any paths."""
    offset = 0
    while True:
        require(buf[offset:offset+6] == b"070701", "newc")
        fields = [int(buf[offset+i:offset+i+8], 16) for i in range(6, 110, 8)]
        name_end = offset + 110 + fields[11]
        require(buf[name_end-1] == 0, "missing NUL")
        name = buf[offset+110:name_end-1]
        start = (name_end + 3) & ~3
        end = start + fields[6]
        next_record = (end + 3) & ~3
        require(next_record <= len(buf), "short record")
        yield name, fields, buf[start:end], buf[offset:next_record]
        offset = next_record
        if name == b"TRAILER!!!":
            require(not any(buf[offset:]), "trailing data")
            return


def encode(name, fields, body):
    f = fields.copy()
    f[6], f[11] = len(body), len(name)+1
    h = b"070701" + b"".join(b"%08X" % value for value in f) + name + b"\0"
    return h + bytes(-len(h) % 4) + body + bytes(-len(body) % 4)


def compose(original, helper):
    entries = list(records(original))
    require(len(entries) == len({r[0] for r in entries}) == 194, "input file list")
    helper_name = b"bin/muyu-pivot"
    output = bytearray()
    for name, fields, body, record in entries:
        if name == b"init":
            checked(body, "bdc8690607d989945c91626b1b353fd354cb548d2114f75710f9baf08b7221e1")
            old = b"exec /bin/switch_root /mnt/newroot /sbin/init\n"
            require(body.endswith(old) and fields[4] == 1, "init")
            body = body[:-len(old)].replace(b"] switch_root ->", b"] pivot_root ->")
            output += encode(name, fields, body + b"exec /bin/muyu-pivot\n")
        else:
            output += record
        if name == b"bin/busybox":
            require(fields[1] == 0o100755 and fields[4] == 1, "mode")
            sibling = fields.copy()
            sibling[0] = max(r[1][0] for r in entries)+1
            output += encode(helper_name, sibling, helper)
    output += bytes(-len(output) % 512)
    result = bytes(output)
    updated = {name: raw for name, _, _, raw in records(result)}
    require(len(updated) == 195 and helper_name in updated, "added helper")
    require([n for n, _, _, raw in entries if updated[n] != raw] == [b"init"], "other changes")
    return result


if __name__ == "__main__":
    stock = checked(Path("stock.cpio.xz").read_bytes(),
                    "61147c75e87511d0e8e401798ef8fd4f3acf10c513833442411fcb3d5e8ffaba")
    helper = checked(Path("muyu-pivot").read_bytes(),
                     "b613b2a39faca10267a222d034324167b52e1146853a8a2c371fb9a672fc7f28")
    result = compose(lzma.decompress(stock), helper)
    packed = subprocess.run(["xz", "-c", "--check=crc32", "--lzma2=dict=1MiB"],
                            input=result, check=True, stdout=subprocess.PIPE).stdout
    require(lzma.decompress(packed) == result, "XZ")
    with Path("pivot.cpio.xz").open("xb") as target:
        target.write(packed)
    print(hashlib.sha256(packed).hexdigest(), len(packed), "pivot.cpio.xz")
