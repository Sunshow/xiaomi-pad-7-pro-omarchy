# SPDX-License-Identifier: MIT
"""Offline checks on previously supplied input. Device collection is excluded."""
import base64
import struct
import zlib

def positions(entry, inode=False):
    length = entry["length"] // BLOCK
    check_at = set(range(64)) | {length // 2, length - 1}
    if inode:
        verify(length==206901,'system length')
        check_at.add(206324)  # mountpoint inodes, independent of the root directory page
    boundary = 0
    for _, size in entry["extents"][:-1]:
        boundary += size // BLOCK
        if boundary < length:
            check_at.update((boundary - 1, boundary))
    left = entry["tree"] // BLOCK
    at = length
    while True:
        for index in sorted(check_at):
            verify(0 <= index < at, "page")
            yield index + (length + left if at != length else 0)
        if at == 1:
            break
        check_at = {i // 128 for i in check_at}
        at = (at + 127) // 128
        left -= at
    verify(left == 0, "tree size")

def offsets(table, inode=True):
    lookup = {}
    for name, entry in table.items():
        for index in positions(entry, inode and name=="system"):
            pos = index * BLOCK
            for start, size in entry["extents"]:
                if pos < size:
                    phys = start + pos
                    verify(phys not in lookup, "duplicate")
                    lookup[phys] = (name, index)
                    break
                pos -= size
            else:
                raise ValueError("bounds")
    verify(530 <= len(lookup) <= 700, "sample budget")
    return lookup

def checked_pages(table, data):
    expected = offsets(table)
    verify(len(data) == len(expected)*(BLOCK+8), "unexpected size")
    pages = {}
    for idx, phys in enumerate(sorted(expected)):
        start = idx * (8 + BLOCK)
        verify(struct.unpack_from("<Q", data, start)[0] == phys, "wrong physical page")
        pages[expected[phys]] = data[start+8:start+8+BLOCK]
    for name, entry in table.items():
        salt = bytes.fromhex(entry["salt"])
        count, left = entry["length"] // BLOCK, entry["tree"] // BLOCK
        curr = {i: b for (k,i), b in pages.items() if k == name and i < count}
        seen = 0
        while count > 1:
            count = (count+127)//128
            left -= count
            upper = {}
            for i, page in curr.items():
                parent = pages[name, entry["length"]//BLOCK+left+i//128]
                j = (i%128)*32
                verify(hashlib.sha256(salt + page).digest() == parent[j:j+32], "sample mismatch")
                upper[i//128] = parent
            seen += len(curr)
            curr = upper
        verify(len(curr)==1 and left==0 and hashlib.sha256(salt+curr[0]).hexdigest()==entry["root"]
               and seen+1==sum(k==name for k,i in pages), "root mismatch")
    return data


if __name__ == "__main__" and "__file__" in globals() and __file__ != "<stdin>":
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from content import BLOCK, manifest, verify, hashlib
    table = manifest(Path(sys.argv[1]).read_bytes())
    print("fixed system pages",len(offsets(table)))
    if len(sys.argv) == 4:
        data = zlib.decompress(base64.b64decode(Path(sys.argv[2]).read_bytes().strip(),validate=True))
        checked_pages(table, data)
        for position in (8, len(data)-1):
            modified = bytearray(data)
            modified[position] ^= 1
            try:
                checked_pages(table, modified)
            except ValueError:
                continue
            raise AssertionError("unexpected sample acceptance")
        with Path(sys.argv[3]).open("xb") as out:
            out.write(data)
        print("matched 8 roots",len(data),hashlib.sha256(data).hexdigest(), "2 corrupt samples correctly rejected")
