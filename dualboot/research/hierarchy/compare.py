# SPDX-License-Identifier: MIT
"""Exercise independent keys sharing an ancestor on diskless virt. No live inputs."""
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import concurrent.futures
import struct
import sys


def check(value, detail):
    if not value:
        raise ValueError(detail)


def make(label, slot):
    # Deliberately model a bare zero, a parent value, and one final terminator.
    parent = "androidboot.hardware=qcom\n"
    child = "androidboot.hardware.sku=lab\n"
    rows = {
        "ordinary": parent,
        "child": parent + child,
        "parent": child + parent,
        "both": parent + child + "androidboot.hardware.revision=1\n",
        "storage": parent + "androidboot.bootdevice.child=lab\n",
        "slot-child": parent + "androidboot.slot_suffix.child=lab\n",
        "opaque": parent + "androidboot.lab=one\nandroidboot.lab.child=two\n",
    }
    cfg = (rows[label] + f"androidboot.slot_suffix=_{slot}\n"
           "androidboot.force_normal_boot=0\nandroidboot.boot_devices=lab-bus\n"
           "androidboot.bootdevice=lab-one\n")
    text = cfg.encode().ljust(864, b"\n") + bytes(1)
    check(len(text) == 865, "size")
    return text + struct.pack("<II", 865, sum(text)) + b"#BOOTCONFIG\n"


def run(out, kernel, archives, case):
    import diskless
    label, slot = case
    args = "init=/init bootconfig lab.pad=".ljust(1436 - len(
        "console=ttyAMA0 earlycon=pl011,0x09000000 loglevel=7 "), "z")
    name = label + "-" + slot
    rd = archives + make(label, slot)
    check(len(rd) == 22337604, "layout")
    with TemporaryDirectory() as tmp:
        log = diskless.run(Path(tmp), kernel, rd, cpu="cortex-a710", el=2, extra=args)
    (out/(name+".log")).write_bytes(log)
    got = [line for line in log.decode(errors="replace").splitlines() if line.startswith("MUYU-")]
    want = [f"MUYU-STAGE force=0 initRecovery=0 fsRecovery=0 mode=0 modules=modules.load fstab=Q "
            f"cfg={slot} early={slot} later={slot} current={slot} active=b sources=1",
            f"MUYU-LAB cfgA={int(slot=='a')} cfgB={int(slot=='b')} cmdA=0 cmdB=0 normal=0 vendor=1"]
    check(all(log.count(tag) == 1 for tag in (b"Linux version 6.1.75-android14",
              b"Load bootconfig: 865 bytes", b"Run /init as init process")) and got == want and
          not any(tag in log for tag in (b"Kernel panic", b"unpacking failed", b"Assertion")), (name, got))
    return name, got[0]


def main():
    check(Path.cwd().name == "stage26" and Path("/tmp") in Path.cwd().parents
          and Path("/.dockerenv").is_file() and len(sys.argv) == 1, "isolated VM fixtures only")
    for key, digest in [
        ("diskless.py", "8953db37a4bd5b4290de7faefc992a11405c3f228645a763a2af3805c641d0c5"),
        ("stage.py", "ea4789ff4bf7dcd325b05e6f06ee84328fa37b99e173ccc49674352c4b7e0292"),
        ("main.cc", "253f34b77f6f13aa9e22b745c2fac41c1436f5751ac67bf79337b38ec0e68024"),
    ]:
        check(sha256(Path(key).read_bytes()).hexdigest() == digest, key)
    import diskless
    import stage
    stage.build()
    kernel = diskless.check_kernel()
    rows = [(p, 0o40755, b"", 0, 0) for p in [
        "lib", "lib/modules", "first_stage_ramdisk", "system", "system/bin", "sbin"]]
    rows += [(p, 0o100400, b"", 0, 0) for p in [
        "lib/modules/modules.load", "lib/modules/modules.load.recovery", "first_stage_ramdisk/fstab.qcom"]]
    data = (diskless.inputs() + diskless.archive(rows)).ljust(22336719, b"\0")
    out = Path("hierarchy")
    out.mkdir()
    labels = ("ordinary", "child", "parent", "both", "storage", "slot-child", "opaque")
    cases = [(k, s) for k in labels for s in "ba"]
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        futures = [pool.submit(run, out, kernel, data, case) for case in cases]
        for f in futures:
            print("PASS", *f.result(), flush=True)
    print("verified", len(cases), "synthetic GKI boots and two-stage slot reads")


if __name__ == "__main__":
    main()
