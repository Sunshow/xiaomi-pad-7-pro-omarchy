# SPDX-License-Identifier: MIT
"""Check the muyu ARM64 Image and System.map used to interpret #M13 and #M15."""
import argparse
from pathlib import Path
import struct

ENTRY = bytes.fromhex("3f2303d5 fd7bbea9 fd030091 f35301a9")
CHAIN = ("start_kernel", "vfs_caches_init", "mnt_init", "sysfs_init",
         "kernfs_create_root", "kernfs_activate", "kernfs_next_descendant_post")


SYSCTL = ("start_kernel", "sched_init", "autogroup_init", "__register_sysctl_init",
          "__register_sysctl_table")


def check(condition, what):
    if not condition:
        raise ValueError(what)


def patch_sites(image, sym):
    sites = []
    counts = {"alternatives": 0, "jump labels": 0, "runtime constants": 0}

    def entries(start, stop, stride):
        first, last = sym[start], sym[stop]
        check(0 <= first <= last <= len(image) and (last - first) % stride == 0, start)
        return range(first, last, stride)

    def interval(kind, offset, size):
        relative, = struct.unpack_from("<i", image, offset)
        target = offset + relative
        check(0 <= target < target + size <= len(image) and
              target % 4 == size % 4 == 0, f"invalid {kind} record")
        sites.append((kind, target, size))
        counts[kind] += 1

    # Layouts of this particular little-endian ARM64 build. Do not assume
    # all architectures use relative offsets or 16-byte jump entries.
    for i in entries("__alt_instructions", "__alt_instructions_end", 12):
        original, replacement = image[i + 10:i + 12]
        if original == 0:
            check(replacement == 0, "empty alternative with nonzero replacement")
            continue
        interval("alternatives", i, original)
    for i in entries("__start___jump_table", "__stop___jump_table", 16):
        interval("jump labels", i, 4)
    for name in sym:
        if name.startswith("__start_runtime_"):
            size = 16 if name.startswith("__start_runtime_ptr_") else 4
            for i in entries(name, name.replace("__start_", "__stop_", 1), 4):
                interval("runtime constants", i, size)
    check(all(counts.values()), "missing text metadata")
    return counts, sites


def inspect(image, symbol_file, chain=CHAIN):
    addresses = {}
    for line in symbol_file.splitlines():
        fields = line.split()
        if len(fields) == 3:
            addresses[fields[2]] = int(fields[0], 16)
    base = addresses["_text"]
    sym = {name: addr - base for name, addr in addresses.items()}
    check(image[:2] == b"MZ" and image[56:60] == b"ARM\x64", "arm64 Image")

    def bounds(name):
        start = sym[name]
        end = min(off for off in sym.values() if off > start)
        check(0 <= start < end <= len(image) and start % 4 == end % 4 == 0, name)
        return start, end

    for caller, child in zip(chain, chain[1:]):
        lo, hi = bounds(caller)
        calls = []
        for pc in range(lo, hi, 4):
            insn, = struct.unpack_from("<I", image, pc)
            if insn >> 26 == 0x25:  # BL with signed imm26 scaled by four
                delta = ((insn & 0x3ffffff) ^ 0x2000000) - 0x2000000
                if pc + 4 * delta == sym[child]:
                    calls.append(pc + 4 - lo)
        check(len(calls) == 1, f"expected one direct call from {caller} to {child}")
        print(f"{caller}+{calls[0]:#x}/{hi-lo:#x} -> {child}")

    begin, end = bounds(chain[-1])
    if chain == SYSCTL:
        check(end - begin == 0x7fc, "sysctl length")
        check(struct.unpack_from("<I", image, begin + 0x54)[0] >> 26 == 0x25, "sysctl BL")
        print("sysctl +0x340..+0x350", *(f"{v:08x}" for v in
                                          struct.unpack_from("<5I", image, begin + 0x340)))
    else:
        check(end - begin == 0xc8 and image[begin:begin + 16] == ENTRY, "function prologue")
    print(f"Image range [{begin:#x}, {end:#x})")
    counts, sites = patch_sites(image, sym)
    for kind, target, size in sites:
        check(target + size <= begin or target >= end, f"{kind} overlaps at {target:#x}")
    print("PASS no overlapping targets", counts)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="matching Image and System.map")
    parser.add_argument("--sysctl", action="store_true", help="check the #M15 sysctl call chain")
    args = parser.parse_args()
    folder = args.directory
    inspect((folder / "Image").read_bytes(), (folder / "System.map").read_text(),
            SYSCTL if args.sysctl else CHAIN)
