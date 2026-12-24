# SPDX-License-Identifier: MIT
"""QEMU-only controls and independent observations for #M17 and #M18."""
from pathlib import Path
import re
import struct

from PIL import Image

from marker import FAT_START, IMAGE_OFFSET, read_checked, require
from span_m17 import LO, HI, LAYOUT, M18_LAYOUT, PATH_OFFSET, checksum, verify

CASES = {"alias": "D0", "pair": "D0", "record": "L0", "sysctl": "D0"}
M18_CASES = {"raw": "D0", "copy": "D0", "loader": "D0", "absent": "L0"}


def paths(mode):
    # The two original snapshots are the actual readbacks from test_entry.py.
    # Combine them to model an additional copy-only failure. This does not
    # reproduce the platform's cache or a live corruption event.
    clean = read_checked(Path("path-clean.bin"), 64,
                         "60e7e07d85d232502f12cd9d794e00bfb07fe4e8190ea66fcc4fed7490962f61")
    alias = read_checked(Path("path-alias.bin"), 64,
                         "f608b0d37df9c31a4f3f8d16bcbe5f79a911418e952c4b3868ae4d96f3a70a9b")
    return {"raw": alias, "copy": clean[:32] + alias[32:], "absent": bytes(64)}.get(mode, clean)


def changes(mode):
    sysctl = (0x3ffb88, bytes.fromhex("00000001" + "00000002" * 4))
    alias = (0x400180, bytes.fromhex("0000000300000004"))
    if mode in ("raw", "copy", "loader"):
        return [alias]
    return {"sysctl": [sysctl], "alias": [alias], "pair": [sysctl, alias],
            "record": [(LAYOUT["muyu_record"], bytes(8))]}.get(mode, [])


def fixture(mode, image, fat, version):
    # Only called on the private QEMU FAT with the virt tree substituted.
    verify(image, Path("System.map").read_text(), version)
    require(image not in fat, "require virt disk")
    if version == "m18":
        start = IMAGE_OFFSET - FAT_START + PATH_OFFSET
        require(fat[start:start+64] == bytes(64), "path reserve")
        fat = fat[:start] + paths(mode) + fat[start+64:]
    for off, data in changes(mode):
        pos = IMAGE_OFFSET - FAT_START + off
        require(fat[pos:pos+len(data)] == image[off:off+len(data)] != data, version + " fixture")
        fat = fat[:pos] + data + fat[pos+len(data):]
    return fat


def early(read, base, version):
    layout = M18_LAYOUT if version == "m18" else LAYOUT
    offsets = [layout["muyu_record"] + 8 + i * 96 for i in range(3)]
    offsets += [layout["muyu_physical"], layout["muyu_first"]]
    return [read(base + off, 96) for off in offsets]


def compare_detail(panel, image, row, label):
    bits = image[0x13532e8:0x13532e8 + 16384]
    for k, c in enumerate(label.encode("ascii")):
        mask = Image.frombytes("1", (16, 32), bits[64*c:64*(c+1)])
        tile = Image.new("RGB", (16, 32), "#12110e")
        tile.paste("#ffcc33", mask=mask)
        left = 320 + 64 * k
        actual = panel.crop((left, row, left + 64, row + 128))
        require(actual.tobytes() == tile.resize((64, 128), Image.NEAREST).tobytes(),
                f"detail {label} character {k}")


def observe(image, mode, panel, text, messages, read, base, records, out, version):
    prefix = version.upper()

    def expect(token):
        require(token in text and token.encode() in messages, token)

    _, _, skip = verify(image, Path("System.map").read_text(), version)
    path = ""
    if version == "m18":
        if mode == "absent":
            expect("M18 L0 missing shim report")
            expect("unverified shim path")
            return
        for i, name in enumerate("RC"):
            addr, observed, count, first, last, mark = struct.unpack_from("<QQIIII", paths(mode), 32*i)
            require(mark == 0x4d180000+i, "invalid path fixture")
            path += f"{name}{count:04d} "
            a, b = (LO + first*64, LO + last*64) if count else (0, 0)
            expect(f"M18 {name} image={addr:x} n={count} first={a:06x} last={b:06x} sum={observed:016x}")
    match = re.search(prefix + " @(" + path + r"S([0-9A-F]{8}) T([0-9A-F]{8}))", text)
    require(match, "source/target")
    expect(match[0])
    source, target = [int(t, 16) for t in match.groups()[1:]]
    require(target % (2 << 20) == 0 and 0x40000000 <= target <= 0x100000000 - LAYOUT["_end"],
            "guest placement")
    compare_detail(panel, image, 0, match[1])
    print("PASS", prefix, "address pixels", match[1])
    require(len(records) == 5, "early records")
    (out / "early.bin").write_bytes(b"".join(records))
    if mode == "record":
        expect(prefix + " L0 incomplete record")
        expect("inconsistent handoff sample")
        return

    span = bytearray(image[LO:HI])
    blocks = []
    for off, data in changes(mode):
        span[off-LO:off-LO+len(data)] = data
        blocks.append((off - LO) // 64)
    actual = read(target + LO, HI - LO, True)
    require(actual == read(base + LO, HI - LO), "VA vs PA")
    (out / "span.bin").write_bytes(actual)
    for i, (a, b) in enumerate(zip(struct.iter_unpack("<I", actual), struct.iter_unpack("<I", span))):
        require(a == b or skip[i // 16] & (1 << (i % 16)), f"unexpected guest word {LO + i*4:#x}")
    for stage, entry in enumerate(records):
        addr, valid, count, first, last, observed = struct.unpack_from("<QIIIIQ", entry)
        require(valid == 0x4d17 and addr == (source if not stage else target) and
                count == len(blocks), f"record {stage}")
        if blocks:
            require((first, last) == (blocks[0], blocks[-1]), f"bounds {stage}")
            data = span[first*64:(first+1)*64]
            require(entry[32:] == data and checksum(struct.unpack("<16I", data)) == observed,
                    f"recorded bytes {stage}")
    print("PASS", prefix, "five records, 64 KiB VA vs PA and linked patch sites")
    if blocks:
        a, b = LO + 64 * blocks[0], LO + 64 * blocks[-1]
        expect(f"{prefix} D0 blocks={len(blocks)} first={a:06x} last={b:06x} sum={observed:016x}")
        label = f"+{a:06X}..{b:06X} N{len(blocks):04d}"
        expect(prefix + " !" + label)
        compare_detail(panel, image, 128, label)
        for k in range(0, 64, 16):
            words = struct.unpack_from("<4I", data, k)
            expect(f"+{a+k:06x} " + " ".join(f"{w:08x}" for w in words))
        expect("handoff block differs from the build")
        print("PASS", prefix, "first differing block, printk, text and enlarged pixels", label)
    else:
        for stage in range(5, 10):
            expect(f"{prefix} W{stage} block checks passed")
        require((prefix + " D").encode() not in messages and (prefix + " L").encode() not in messages, "unexpected warning")
        print("PASS", prefix, "W5 through W9")
