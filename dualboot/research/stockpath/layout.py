# SPDX-License-Identifier: MIT
"""Artificial block layouts for the RAM-only Boot Control component test."""
from struct import pack_into
from zlib import crc32

PAGE = 4096
# Nonboot attribute samples correspond to the earlier A-active capture. Two
# extra sentinel pairs are normally on another LUN; keep them on this single
# fake disk to test *label selection*, not the physical multi-LUN transaction.
LABELS = ("uefi aop aop_config tz hyp modem bluetooth abl dsp keymaster boot devcfg "
          "qupfw vbmeta dtbo uefisecapp imagefv shrm cpucp featenabler vendor_boot "
          "qweslicstore recovery xbl_ramdump init_boot cpucp_dtb pvmfw").split()
SENTINELS = ["countrycode", "vbmeta_system"]


def labels():
    a = [k + "_a" for k in LABELS]
    b = [k + "_b" for k in LABELS]
    return a[:21] + ["spare"] + a[21:] + b + [k + s for k in SENTINELS for s in ("_a", "_b")]


def model():
    """9 pages in the same order as slotclient fixture.table()."""
    mbr = bytearray(PAGE)
    pack_into("<B3xII", mbr, 450, 0xee, 1, 4095)
    mbr[510:512] = b"\x55\xaa"
    entries = bytearray(3 * PAGE)
    for i, name in enumerate(labels()):
        start = 256 + i * 64
        if name == "spare":
            flag = 0
        else:
            base, suffix = name.rsplit("_", 1)
            states = (0x77, 0x72) if base == "boot" else (0x7f, 0xfb)
            if base in SENTINELS:
                states = (4, 0)
            flag = states[suffix == "b"]
        pack_into("<16s16sQQQ72s", entries, i * 128, bytes([1 + i]) * 16,
                  bytes([129 + i]) * 16, start, start + 63, flag << 48, name.encode("utf-16le"))

    def copy(at, other, pos):
        header = bytearray(PAGE)
        pack_into("<8sIIIIQQQQ16sQIII", header, 0, b"EFI PART", 65536, 92, 0, 0,
                  at, other, 6, 4088, b"SYNTHETIC_TRIAL", pos, 96, 128, crc32(entries))
        pack_into("<I", header, 16, crc32(header[:92]))
        return header + entries

    return bytes(mbr + copy(1, 4095, 2) + copy(4095, 1, 4089))
