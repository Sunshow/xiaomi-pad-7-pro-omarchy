# SPDX-License-Identifier: MIT
"""Exercise read-only hypotheses with an inert GKI guest and no device I/O."""
import concurrent.futures
from hashlib import sha256
from pathlib import Path
import struct
import sys

import compare

EXTRA = {
    "super": "super_partition=super",
    "normal": "bootmode=normal",
    "ufs": "fstab_suffix=ufs",
    "default": "fstab_suffix=default",
    "no-recovery": "recovery=0",
    "no-force": "force_recovery=0",
    "alternate": "super_partition=other",
    "slot-alt": "slot=b",
    "nested": "super_partition.extra=lab",
}


def make(label, slot):
    data = (b"androidboot.hardware=qcom\nandroidboot.hardware.sku=lab\n"
            b"androidboot.bootdevice=1d84000.ufshc\nandroidboot.boot_devices=soc/1d84000.ufshc\n"
            b"androidboot.force_normal_boot=0\n" +
            f"androidboot.slot_suffix=_{slot}\nandroidboot.{EXTRA[label]}\n".encode())
    body = data.ljust(864, b"\n") + bytes(1)
    return body + struct.pack("<II", 865, sum(body)) + b"#BOOTCONFIG\n"


if __name__ == "__main__":
    check = compare.check
    check(Path.cwd().name == "stage26" and Path("/tmp") in Path.cwd().parents
          and Path("/.dockerenv").is_file() and len(sys.argv) == 1, "isolated guest only")
    for name, digest in [
        ("compare.py", "b778555a06528b7bcf2e43bb21847acc49a0fcd460f431e5a9e6b2b03ba44e4d"),
        ("diskless.py", "8953db37a4bd5b4290de7faefc992a11405c3f228645a763a2af3805c641d0c5"),
        ("stage.py", "ea4789ff4bf7dcd325b05e6f06ee84328fa37b99e173ccc49674352c4b7e0292"),
        ("main.cc", "253f34b77f6f13aa9e22b745c2fac41c1436f5751ac67bf79337b38ec0e68024"),
    ]:
        check(sha256(Path(name).read_bytes()).hexdigest() == digest, name)
    import diskless
    import stage
    stage.build()
    kernel = diskless.check_kernel()
    rows = [(p, 0o40755, b"", 0, 0) for p in [
        "lib", "lib/modules", "first_stage_ramdisk", "system", "system/bin", "sbin"]]
    rows += [(p, 0o100400, b"", 0, 0) for p in [
        "lib/modules/modules.load", "lib/modules/modules.load.recovery", "first_stage_ramdisk/fstab.qcom"]]
    data = (diskless.inputs() + diskless.archive(rows)).ljust(22336719, b"\0")
    out = Path("survey30")
    out.mkdir()
    cases = [(k, s) for k in EXTRA for s in "ba"]
    compare.make = make
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        futures = [pool.submit(compare.run, out, kernel, data, case) for case in cases]
        for f in futures:
            print("PASS", *f.result(), flush=True)
    print("verified", len(cases), "synthetic GKI reads, not boot authorization")
