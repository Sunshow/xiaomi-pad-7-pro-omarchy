# SPDX-License-Identifier: MIT
"""Decode only the three numeric #M29 reports. Never select a boot target."""
import re
import sys

WINDOWS = ("image", "original", "ramdisk-copy", "tree-copy")


def fields(lines, pattern):
    matches = [m.groups() for text in lines if (m := re.fullmatch(pattern, text))]
    if len(matches) != 1:
        raise ValueError("expected one complete report per section")
    return matches[0]


def decode(lines):
    desc, wb, conv, types = fields(lines, r"M29 ranges desc=([0-9a-f]{1,6}) wb=(\d{1,16}) "
                                   r"conventional=(\d{1,16}) types=([0-9a-f]{16})")
    flags, counts, total, requested = fields(lines, r"M29 banks masks=([0-9a-f]{1,5}) "
                                            r"counts=([0-9a-f]{16}) declared=([0-9a-f]{1,16}) "
                                            r"requested=([0-9a-f]{1,16})")
    status, zeros, rows, parents, children, before, after = fields(
        lines, r"M29 view=([0-9a-f]{2}) zeros=(\d{1,3}) rows=(\d{1,2}) parents=([0-9a-f]{4}) "
               r"children=([0-7]) pair=([0-9a-f]{5})/([0-9a-f]{5})")
    desc, types, flags, counts, total, requested = (
        int(x, 16) for x in (desc, types, flags, counts, total, requested))
    wb, conv = int(wb), int(conv)
    if not 0 < (desc & 65535) <= 4096 or conv > wb or wb >= 1 << 52:
        raise ValueError("missing or inconsistent EFI descriptor totals")
    if flags & 128 or int(zeros) > 865 or int(rows) > 49:
        raise ValueError("invalid counters")
    if status == '00' and ((before, after) != ('19a11', '19a09') or not 5 <= int(rows) <= 48
                           or parents not in ('0000', '0100') or (parents == '0100') != (children != '0')):
        raise ValueError("inconsistent copy report")
    report = [f"view={status} zeros={zeros} rows={rows} parents={parents} children={children} "
              f"pair={before}/{after}",
              f"EFI descriptors={desc & 65535} wb_bytes={wb << 12} conventional_bytes={conv << 12}",
              f"DT flags={flags & 255:02x} rows={counts & 65535} fixed={counts >> 16 & 65535} "
              f"dynamic={counts >> 32 & 65535} zero={counts >> 48} declared={total} requested={requested}"]
    for i, name in enumerate(WINDOWS):
        hit, full = (desc >> (16+i)) & 1, (desc >> (20+i)) & 1
        bank, covered, fixed = ((flags >> (n+i)) & 1 for n in (8, 12, 16))
        kind = (types >> (16*i)) & 65535
        if full > hit or covered > bank or hit != bool(kind):
            raise ValueError("inconsistent range masks")
        report.append(f"{name} EFI_hit={hit} EFI_full={full} types={kind:04x} "
                      f"DT_hit={bank} DT_full={covered} DT_fixed={fixed}")
    return report


if __name__ == "__main__":
    print(*decode(sys.stdin.read().splitlines()), sep="\n")
