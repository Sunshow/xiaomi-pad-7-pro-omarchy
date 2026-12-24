# SPDX-License-Identifier: MIT
"""Make a RAM-only #M22 from the exact #M21. No change outside Linux."""
from pathlib import Path
import tempfile
from pack import DISK_SIZE, FILES, require, run, verify_disk
import pack_m21 as prev
from pack_m21 import DTB, EMPTY, REPORT, FAT, KSIZE, OFFSET, SIZE, checked

IMAGE = "d8fe570e0f4d76489b9aa6b6512824c9c6e298762ab60294ee0bc79fdaba34f2"
DISK = "a938565f245084c42c27658b31260eeee89475b5f1d9726dbaa3ad649d6fa132"
TRIAL = "9208fad3b686998d47380f0af4d14bc4a68d7696705ff5b4eee0226c543afd1a"


def candidate(base, image):
    checked(base, SIZE, prev.TRIAL)
    old = checked(base[FAT+OFFSET:FAT+OFFSET+KSIZE], KSIZE, prev.IMAGE)
    checked(image, KSIZE, IMAGE)
    require(image.count(EMPTY) == 1 and image.index(EMPTY) == REPORT-OFFSET, "report offset")
    require(image.count(checked(base[FAT+DISK_SIZE:][:66634], 66634, DTB)) == 1, "DTB")
    output = base[:FAT+OFFSET] + image + base[FAT+OFFSET+KSIZE:]
    checked(output[FAT:FAT+DISK_SIZE], DISK_SIZE, DISK)
    require(output.count(image) == 1 and output.replace(image, old) == base, "inverse")
    return checked(output, SIZE, TRIAL)


if __name__ == "__main__":
    args = [Path(n).read_bytes() for n in ["ram04-m21.img", "Image"]]
    result = candidate(*args)
    for i in (0, 1):
        for damaged in (args[i][:-1], args[i][:-1]+bytes([args[i][-1] ^ 1])):
            bad = args.copy()
            bad[i] = damaged
            try:
                candidate(*bad)
            except ValueError:
                continue
            raise ValueError("damaged input")
    with tempfile.TemporaryDirectory() as tmp:
        f = Path(tmp)/"fat"
        f.write_bytes(result[FAT:FAT+DISK_SIZE])
        run("fsck.fat", "-n", f)
        verify_disk(f, FILES)
    p = Path("ram04-m22.img")
    with p.open("xb") as f:
        f.write(result)
    require(p.read_bytes() == result, "readback")
    print("PASS", SIZE, TRIAL, "inverse to #M21, FAT and four damaged inputs")
