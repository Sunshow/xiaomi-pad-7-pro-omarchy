# SPDX-License-Identifier: MIT
"""In-memory data for a 16 MiB QEMU-only disk. No device input or output."""
from struct import pack_into
from zlib import crc32

SECTOR = 4096
LAST = 4095
COUNT = 96
NAMES = ("boot_a", "boot_b", "data")
# Inputs cover both target choices, both successful bits and adverse states.
# The expected tuple is (active slot, successful mask, unbootable mask).
CASES = {
    "baseline": (0x72, 0x67, "b/3/0"),
    "other": (0x77, 0x62, "a/3/0"),
    "pending-a": (0x32, 0x67, "b/2/0"),
    "pending-b": (0x72, 0x27, "b/1/0"),
    "retired": (0x82, 0x67, "b/2/1"),
    "inactive": (0x72, 0x63, "invalid"),
    "both": (0x76, 0x67, "invalid"),
    "primary-crc": (0x72, 0x67, "invalid"),
    "backup-crc": (0x72, 0x67, "invalid"),
    "split": (0x72, 0x67, "invalid"),
    "repeat": (0x72, 0x67, "invalid"),
    "wrong-label": (0x72, 0x67, "invalid"),
}

def table(case):
    a, b, expected = CASES[case]
    # No real GUIDs or partition contents. Leave two pages between backup
    # entries and header as observed on LUN4. Read entry positions from GPT.
    mbr = bytearray(SECTOR)
    pack_into("<B3xII", mbr, 450, 0xEE, 1, LAST)
    mbr[510:512] = b"\x55\xaa"
    entries = bytearray(128 * COUNT)
    for i, label in enumerate(NAMES):
        if case == "repeat" and i == 1:
            label = "boot_a"
        if case == "wrong-label" and i == 0:
            label = "boot_c"
        start = 512 + i * 1024
        pack_into("<16s16sQQQ72s", entries, i * 128, b"TEST_PARTITION", bytes([i+1])*16,
                  start, start+511, (a, b, 0)[i] << 48, label.encode("utf-16le"))
    def copy(backup):
        data = entries.copy()
        if case == "split" and backup:
            data[54] ^= 4
            data[128+54] ^= 4
        header = bytearray(SECTOR)
        here, other, pos = (LAST, 1, LAST-6) if backup else (1, LAST, 2)
        pack_into("<8sIIIIQQQQ16sQIII", header, 0, b"EFI PART", 65536, 92, 0, 0,
                  here, other, 6, LAST-7, b"QUERY_TEST_DISK", pos, COUNT, 128, crc32(data))
        pack_into("<I", header, 16, crc32(header[:92]))
        if case == "primary-crc" and not backup:
            header[16] ^= 1
        if case == "backup-crc" and backup:
            data[-1] ^= 1
        return header + data
    return bytes(mbr + copy(False) + copy(True)), expected
