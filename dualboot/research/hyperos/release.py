# SPDX-License-Identifier: MIT
"""Read the version descriptors in previously verified local AVB records.

Never change boot images, construct boot arguments or infer a hardware result.
"""
import argparse
from hashlib import sha256
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "menuvm"))
from measure import PARTS

CHAIN = "a0f295b7deb5189fd12e6257eef3552d7b8751c4dc3afb41b1615465348ab9b3"
# (source metadata record, expected OS, patch-level descriptor count)
RELEASE = {"boot": ("boot_a", "14", 2), "init_boot": ("vbmeta_a", "14", 1),
           "vendor": ("vbmeta_a", "14", 2), "system": ("vbmeta_system_a", "15", 1)}


def require(ok):
    if not ok:
        raise ValueError("inconsistent local version records")


def properties(data):
    """Yield AVB property descriptors, including repeated ones, in disk order."""
    require(len(data) >= 256 and data[:4] == b"AVB0")
    auth, aux = struct.unpack_from(">QQ", data, 12)
    offset, length = struct.unpack_from(">QQ", data, 96)
    require(256 + auth + aux == len(data) and offset + length <= aux)
    pos = 256 + auth + offset
    end = pos + length
    while pos < end:
        require(end - pos >= 16)
        tag, size = struct.unpack_from(">QQ", data, pos)
        pos += 16
        require(size % 8 == 0 and size <= end - pos)
        if tag == 0:
            require(size >= 18)
            nk, nv = struct.unpack_from(">QQ", data, pos)
            key = pos + 16
            val = key + nk + 1
            require(nk and val + nv < pos + size and data[val - 1] == data[val + nv] == 0)
            yield data[key:val - 1], data[val:val + nv]
        pos += size


def read_chain(backups):
    records = []
    h = sha256()
    for name, offset, length, pin in PARTS:
        folder = "android-review-20261223" if name == "recovery_a" else "slot_a"
        path = backups / folder / (name + ".img")
        require(path.is_file() and not path.is_symlink())
        with path.open("rb") as f:
            f.seek(offset)
            data = f.read(length)
        require(len(data) == length and sha256(data).hexdigest() == pin)
        h.update(data)
        records.extend((name, k, v) for k, v in properties(data))
    require(sum(part[2] for part in PARTS) == 12928 and h.hexdigest() == CHAIN)
    return records


def validate(records):
    for part, (source, version, copies) in RELEASE.items():
        for key, value, number in (("os_version", version, 1), ("security_patch", "2025-04-01", copies)):
            field = ("com.android.build." + part + "." + key).encode("ascii")
            matches = [(name, v) for name, k, v in records if k == field]
            require(matches == [(source, value.encode("ascii"))] * number)


def controls(records):
    tested = 0
    for i, (name, field, value) in enumerate(records):
        if not any(field.startswith(("com.android.build." + p + ".").encode()) for p in RELEASE):
            continue
        if not field.endswith((b".os_version", b".security_patch")):
            continue
        for replacement in ([], [(name, field, value + b"0")], [("other", field, value)]):
            try:
                validate(records[:i] + replacement + records[i + 1:])
            except ValueError:
                tested += 1
            else:
                raise AssertionError("invalid version observation accepted")
    require(tested == 30)
    print("Rejected", tested, "missing, changed or misplaced descriptors")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("backups", type=Path)
    parser.add_argument("--test", action="store_true")
    args = parser.parse_args()
    try:
        rows = read_chain(args.backups)
        validate(rows)
    except (ValueError, OSError, struct.error):
        raise SystemExit("Local factory data incomplete or unexpected.") from None
    print("Four pinned VBMeta records, 12928 bytes. Hardware inputs unknown.")
    for part, (source, version, copies) in RELEASE.items():
        print(part, "OS", version, "patch 2025-04-01 x", copies, "from", source)
    if args.test:
        controls(rows)
