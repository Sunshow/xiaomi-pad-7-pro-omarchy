# SPDX-License-Identifier: MIT
"""Decode the numeric Linux #M30 observations. No device access or boot actions."""
import sys
from read29 import decode as previous, fields, WINDOWS

NAMES = ("slot", "slot_suffix", "force_normal_boot", "mode", "recovery",
         "bootmode", "android_dt_dir", "fstab_suffix", "hardware", "bootdevice",
         "boot_devices", "boot_device", "super_partition", "force_recovery", "skip_initramfs")
LITERALS = ("other", "0", "1", "_a", "_b", "a", "b", "normal", "recovery",
            "charger", "qcom", "super", "default", "ufs", "true", "false")
MATCH = {(12, 11), (5, 7), (7, 12), (7, 13), (13, 1), (4, 1)}


def decode(lines):
    records = [line for line in lines if line.startswith("M30 ")]
    result = previous(["M29 " + line[4:] for line in records])
    status, count, seen, sub, known, arrays, storage, kinds = fields(
        records, r"M30 sources status=([0-9a-f]{2}) rows=(\d{1,2}) seen=([0-9a-f]{4}) "
                 r"nested=([0-9a-f]{4}) known=([0-9a-f]{4}) arrays=([0-9a-f]{4}) "
                 r"storage=([0-9a-f]{2}) kinds=([0-9a-f]{16})")
    sandbox, pair = fields(records, r"M30 sandbox=([0-9a-f]{2}) pair=([0-9a-f]{5}/[0-9a-f]{5})")
    nums = fields(records, r"M30 dynamic-ranges counts=([0-9a-f]{16}) flags=([0-9a-f]{16}) "
                           r"free=([0-9a-f]{1,16}) hits=([0-9a-f]{16}) align=([0-9a-f]{1,16}) "
                           r"largest=([0-9a-f]{1,16})")
    a, b, size, hits, align, largest = (int(v, 16) for v in nums)
    plain, bounded, bad = (a >> i & 65535 for i in (0, 16, 32))
    charges = [hits >> (i*16) & 65535 for i in range(4)]
    modes = [b >> i & 65535 for i in (0, 16, 32)]
    if a >> 48 or b >> 48 or max(charges) > bounded or max(modes) > plain + bounded:
        raise ValueError("dynamic counts")
    result.append(f"unrestricted={plain} bounded={bounded} invalid={bad} unrestricted_bytes={size} "
                  f"max_alignment={align} largest_request={largest} no_map={modes[0]} "
                  f"reusable={modes[1]} cma_default={modes[2]}")
    result.append("bounded intersections " + " ".join(f"{k}={v}" for k, v in zip(WINDOWS, charges)))
    seen, sub, known, arrays, storage, kinds = (
        int(v, 16) for v in (seen, sub, known, arrays, storage, kinds))
    if (seen | sub) >> 15 or (known | arrays) & ~seen or storage & ~0x77 or kinds >> 60:
        raise ValueError("source masks")
    mask = 0
    for i, name in enumerate(NAMES):
        bit, kind = 1 << i, kinds >> (4*i) & 15
        if kind and not seen & bit:
            raise ValueError("literal without key")
        if seen & bit:
            if (i, kind) in MATCH:
                mask |= bit
            result.append(f"{name} class={LITERALS[kind]} array_or_empty={int(bool(arrays & bit))}")
        if sub & bit:
            result.append(f"{name} has descendant")
    if mask != known or int(count) > 49:
        raise ValueError("inconsistent source class")
    eligible = (result[0].startswith("view=08 ") and status == "00" and known and not arrays
                and not sub & ~0x100 and not seen & ~(0x706 | known))
    if bool(eligible) != (sandbox != "ff") or (sandbox == "00" and pair != "19a11/19a09") or (
            sandbox == "ff" and pair != "00000/00000"):
        raise ValueError("inconsistent private comparison")
    result.append(f"scan={status} rows={count} extra={seen & ~0x706:04x} recognized={known:04x} "
                  f"storage={storage:02x} sandbox={sandbox} pair={pair}")
    return result


if __name__ == "__main__":
    print(*decode(sys.stdin.read().splitlines()), sep="\n")
