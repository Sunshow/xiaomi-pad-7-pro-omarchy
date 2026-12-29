# SPDX-License-Identifier: MIT
"""Build the two fixed virtual first-stage inputs. Never edit the source archives."""
from hashlib import sha256
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from volumes import check, isolated, read

PINS = {
    "a-virt": "b62112ca4395b88d916d3c81622e4f84329977e8d6cd428fc194c765378390d5",
    "sample-virt": "97e0fc4f19b67d57cf0f6704212503208275395a84f348a6c4848f5690bc8650",
}


def build():
    isolated()
    read("diskless.py", "8953db37a4bd5b4290de7faefc992a11405c3f228645a763a2af3805c641d0c5")
    import diskless
    check(Path(diskless.__file__).resolve() == Path.cwd() / "diskless.py", "archive helper")
    sample = read("../lab/model42/source.rd", "9d80b60445106b28613e4368a917e93a980e6a36e5d16f12098d324a2cee583c")
    fstab = read("../vm/first-stage.fstab", "c869b5b794f0cd1bb907a2798919a50a1ccb5b5e31e112b486ae548ee4c8c15f")
    prefix = diskless.archive([
        ("first_stage_ramdisk", 0o40755, b"", 0, 0),
        ("first_stage_ramdisk/fstab.qcom", 0o100644, fstab, 0, 0),
    ])
    # The lab fixture contains the stock generic ramdisk followed by
    # padding and synthetic QEMU configuration, with no device identifiers.
    body = sample[20026575:-885]
    check(sha256(body[:2307770]).hexdigest() ==
          "8573afb012d0728785d2ef8db32fe705a58e4cf5d4473473aed878c4e71c3341", "generic")
    cfg = sample[-885:-20]
    key = b"androidboot.slot_suffix=_b\n"

    def trailer(data):
        return struct.pack("<II", len(data), sum(data)) + b"#BOOTCONFIG\n"

    check(len(sample) == 22337604 and cfg.count(key) == 1 and sample[-20:] == trailer(cfg), "sample")
    for name, params in (("a-virt", cfg.replace(key, b"androidboot.slot_suffix=_a\n")), ("sample-virt", cfg)):
        data = prefix + body + params + trailer(params)
        check(sha256(data).hexdigest() == PINS[name], name)
        target = Path(name)
        if target.exists():
            check(read(target, PINS[name]) == data, "previous evidence differs")
        else:
            with target.open("xb") as f:
                f.write(data)
        print("MATCH", name, len(data), PINS[name])


if __name__ == "__main__":
    build()
