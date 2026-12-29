# SPDX-License-Identifier: MIT
"""Negative controls using immutable local extracts. No subprocesses or devices."""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from evidence import audit, failure, native, read, returned, slots


def reject(fn, *args):
    try:
        fn(*args)
    except ValueError:
        return 1
    raise AssertionError("incorrect capture accepted by " + fn.__name__)


def change(text, before, after):
    if text.count(before) != 1:
        raise AssertionError("missing fixture")
    return text.replace(before, after)


def run_controls(root, boot_a):
    audit(root, boot_a)
    a = root / "native"
    main, stages, reason = [read(root / "checks" / name)
                            for name in ("mount-error.txt", "boot-stages.txt", "reason.txt")]
    count = 0
    for item in ("1022 bytes", "first stage", "second stage", "Waited 0ms",
                 "decryptWithKeystoreKey failed", "try backup", "cryptfs mountFstab"):
        count += reject(failure, change(main, item, "absent"), stages, reason)
    for code in ("-33", "-380", "38"):
        count += reject(failure, change(main, "-38", code), stages, reason)
    for other in ("F2FS-fs (sda21): Mounted", "kmsg 314452", "324f4a64"):
        count += reject(failure, main, change(stages, other, "other"), reason)
    count += reject(failure, main + main, stages, reason)
    count += reject(failure, main.replace("3036 <", "3038 <"), stages, reason)
    count += reject(failure, main, stages, change(reason, "--prompt_and_wipe_data", "--wipe_data"))
    for row in main.splitlines():
        if "device-mapper: verity:" in row:
            count += reject(failure, main.replace(row, ""), stages, reason)
    sample = read(a / "desktop.txt")
    props = read(a / "native-public-props.json")
    for row in sample.splitlines():
        if row.startswith(("  ", "snapshot status ", "update_engine process ")):
            continue
        count += reject(native, change(sample, row, ""), props)
        count += reject(native, change(sample, row, row + "\n" + row), props)
    count += reject(native, sample, change(props, "_a\\n", "_b\\n"))
    count += reject(native, sample, change(props, "metadata.enabled=true", "metadata.enabled=false"))
    phases = [json.loads(read(a / (name + ".json")))
              for name in ("before-a", "selected-a", "before-b", "selected-b")]
    for i, phase in enumerate(phases):
        count += reject(slots, phases[:i] + phases[i + 1:])
        for key in ("current-slot", "slot-successful:b", "slot-unbootable:a",
                    "slot-retry-count:b", "snapshot-update-status"):
            copy = list(phases)
            copy[i] = dict(phase, **{key: "unknown"})
            count += reject(slots, copy)
    h = read(a / "success/health-after.txt")
    bcb = read(a / "success/bcb-after.txt")
    for field in ("0-7", "running", "wifi:connected", "generation_errs", "bootonce-bootloader"):
        count += reject(returned, change(h, field, "other"), bcb)
    count += reject(returned, h, reason)
    count += reject(returned, h, change(bcb, "args 0", "args 58"))
    print("Rejected", count, "inconsistent captures")


if __name__ == "__main__":
    run_controls(*(Path(s) for s in sys.argv[1:]))
