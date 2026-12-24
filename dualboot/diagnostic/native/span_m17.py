# SPDX-License-Identifier: MIT
"""Build and verify the block checksums of #M17 and #M18."""
import argparse
from collections import Counter
from pathlib import Path
import struct

from verify_text import check, patch_sites

LO, HI = 0x3f8000, 0x408000
BLOCKS = (HI - LO) // 64
SIZE = BLOCKS * 18
LAYOUT = {"muyu_table": 0x1d5a0f8, "muyu_physical": 0x1d58800,
          "muyu_record": 0x1d58028, "muyu_first": 0x1d59000,
          "__register_sysctl_table": 0x3ff848, "sysctl_is_alias": 0x400138,
          "kernfs_next_descendant_post": 0x40391c, "start_kernel": 0x1c80c68,
          "__log_buf": 0x3c88128, "mmu_enabled_at_boot": 0x1d5eba8,
          "__start_notes": 0x1c74cac, "__stop_notes": 0x1c74d00,
          "_edata": 0x3c81200, "_end": 0x3e30000}
M18_LAYOUT = dict(LAYOUT, muyu_record=0x1d58008, start_kernel=0x1c80e14)
PATH_OFFSET = M18_LAYOUT["muyu_record"] + 0x158


def checksum(words, skip=0):
    total = 0
    for index, word in enumerate(words):
        if skip & (1 << index):
            word = 0
        total = (total * 65599 + word) & ((1 << 64) - 1)
    return total


def references(image, symbol_file, version="m17"):
    check(version in ("m17", "m18"), "unknown version")
    layout = LAYOUT if version == "m17" else M18_LAYOUT
    syms = {v[2]: int(v[0], 16) for v in map(str.split, symbol_file.splitlines()) if len(v) == 3}
    sym = {name: value - syms["_text"] for name, value in syms.items()}
    for name, offset in layout.items():
        check(sym[name] == offset, version + " layout: " + name)
    check(image[56:60] == b"ARM\x64" and len(image) == sym["_edata"] and
          image.startswith(f"#{version.upper()} SMP ".encode(), 0x1738e2d), version + " Image")
    if version == "m18":
        check(image[PATH_OFFSET:PATH_OFFSET + 64] == bytes(64), "prepopulated path")
        check(struct.unpack_from("<Q", image, sym["muyu_record"])[0] == 0x4d17, "path magic")
    check(sym["__initdata_begin"] <= sym["muyu_table"] < sym["__initdata_end"] - SIZE,
          "table bounds")
    # This build has only ELF64 RELA. Never silently exclude an unexpected
    # relocation, a multiword target or one of the three observed contexts.
    check(sym["__pi_relr_start"] == sym["__pi_relr_end"], "unexpected RELR")
    a, b = sym["__pi_rela_start"], sym["__pi_rela_end"]
    check(0 <= a < b <= len(image) and (b - a) % 24 == 0, "RELA bounds")
    for address, _, _ in struct.iter_unpack("<QQq", image[a:b]):
        target = address - syms["_text"]
        check(target + 8 <= LO or target >= HI, "RELA in probe")
    _, sites = patch_sites(image, sym)
    skip = [0] * BLOCKS
    counts = Counter()
    for kind, target, size in sites:
        if target + size <= LO or target >= HI:
            continue
        check(size == 4 and LO <= target < HI, "unexpected patch size")
        block, pos = divmod(target - LO, 64)
        bit = 1 << (pos // 4)
        check(not skip[block] & bit, "duplicate site")
        skip[block] |= bit
        counts[kind] += 1
    check(counts == {"alternatives": 45, "jump labels": 5}, "unexpected patch counts")
    for offset in (0x3ffb88, 0x400180, 0x40391c):
        check(not skip[(offset - LO) // 64], "observed block masked")
    words = list(struct.iter_unpack("<16I", image[LO:HI]))
    return [checksum(row) for row in words], [checksum(row, m) for row, m in zip(words, skip)], skip


def binary(refs):
    return struct.pack("<1024Q1024Q1024H", *refs[0], *refs[1], *refs[2])


def verify(image, symbols, version="m17"):
    refs = references(image, symbols, version)
    off = LAYOUT["muyu_table"]
    check(image[off:off + SIZE] == binary(refs), "reference does not match linked Image")
    return refs


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("generate", "check"))
    parser.add_argument("folder", type=Path)
    parser.add_argument("--version", choices=("m17", "m18"), default="m17")
    args = parser.parse_args()
    image = (args.folder / "Image").read_bytes()
    symbols = (args.folder / "System.map").read_text()
    if args.action == "check":
        verify(image, symbols, args.version)
        print("PASS", args.version, "1024 original + 1024 masked blocks, 50 patch words, no text relocations in span")
        return
    off = LAYOUT["muyu_table"]
    check(image[off:off + SIZE] == bytes(SIZE), "need unpopulated first link")
    for name, values in zip(("original", "stable", "skip"), references(image, symbols, args.version)):
        print(f".{name} = {{")
        for i in range(0, len(values), 4):
            print("    " + ", ".join(f"{v:#x}ULL" for v in values[i:i+4]) + ",")
        print("},")


if __name__ == "__main__":
    main()
