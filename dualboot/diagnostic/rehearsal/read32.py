# SPDX-License-Identifier: MIT
"""Cross-check a Linux #M32 report. Never access or select any boot target."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "placement"))
from read31 import decode as previous, require, fields


def decode(lines):
    records = [s for s in lines if s.startswith("M32 ")]
    require(len(records) == 18, "incomplete or repeated #M32 records")
    result = previous(["M31 " + s[4:] for s in records])
    p, g = fields(records, r"M32 probe=([0-9a-f]{16}) geometry=([0-9a-f]{4})")
    probe = int(p, 16)
    masks, counts = fields(records, r"M32 banks masks=([0-9a-f]{1,5}) counts=([0-9a-f]{16}) "
                           r"declared=[0-9a-f]{1,16} requested=[0-9a-f]{1,16}")
    info = fields(records, r"M32 guard=([0-9a-f]{16}) treecopy=([0-9a-f]{16}) "
                  r"board=([0-9a-f]{16}) paircopy=([0-9a-f]{16})")
    guard, size, board, pair = (int(n, 16) for n in info)
    require(guard < 1 << 17 and board < 1 << 11 and pair < 1 << 12, "reserved bits")
    if any((guard, size, board, pair)):
        require(probe & 0x7fff == 0x7fff, "read after incomplete allocation")
    if guard & 0xffff:
        require(guard & 1, "unvalidated FDT")
    else:
        require(not (size or board or pair), "facts without FDT")
    if guard & 0x800:
        require(guard & 0x2ff == 0x2ff, "inconsistent parent")
    if guard & 0x1000:
        require(guard & 0x800 and (int(counts, 16) >> 32 & 65535) == 12, "dynamic layout")
    if board & (4 | 16):
        require(board & 1, "missing controller")
    if board & (8 | 32 | 256):
        require(board & 2, "missing PHY")
    if board & 128:
        require(board & 3 == 3, "link without endpoints")
    widths = (pair & 15, pair >> 4 & 15)
    for i, width in enumerate(widths):
        present = pair >> (8+i) & 1
        matches = pair >> (10+i) & 1
        require(width in (0, 4, 8) and (not width or present) and
                (not matches or width), "pointer format")
        if present:
            require((width == 8 and matches) == (int(masks, 16) >> i & 1), "Linux pointer mismatch")
    copied = bool(guard & 0x2000)
    if copied:
        require(guard & 0x1fff == 0x1fff and 40 <= size <= 0x200000 and
                pair in (0xf44, 0xf88), "unverified input to protected copy")
    else:
        require(not size and not guard & 0xc000, "comparisons without a copy")
    if probe == 0x7fffff:
        require("M32 in-place checked=1 DT=1 RD=1" in records and
                "M32 EFI count=1 types=1 first=b6000000+2000000 reserved=2000000 checked=45464921" in records,
                "original data or EFI evidence")
    result.append(f"guard={guard:05x} protected_copy={int(copied)} tree_bytes={size} "
                  f"equal={guard >> 14 & 1} hardware_same={guard >> 15 & 1} rd_crc={guard >> 16 & 1}")
    result.append(f"pair={pair:03x} widths={widths[0]}/{widths[1]} start={pair >> 10 & 1} end={pair >> 11 & 1}")
    result.append(f"board={board:03x} ufs_enabled={board >> 2 & 1} phy_enabled={board >> 3 & 1} "
                  f"linked={board >> 7 & 1} storage_tree_match={int(board == 0x7ff)}")
    ok = probe == 0x7fffff and g == "0fff" and guard == 0x1ffff and board == 0x7ff and pair == 0xf88
    result.append(f"copy_and_storage_checks={int(ok)}")
    return result


if __name__ == "__main__":
    print(*decode(sys.stdin.read().splitlines()), sep="\n")
