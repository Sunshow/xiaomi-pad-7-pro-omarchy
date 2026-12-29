# SPDX-License-Identifier: MIT
"""Reconcile the saved RAM / 45 incident and native A control. No device access.

These are observations of one build, not a check that authorizes booting or
changing a slot. Never include raw logs, boot IDs or GPT tables in a report.
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import struct


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def read(path, limit=65536):
    require(path.is_file() and not path.is_symlink() and path.stat().st_size <= limit,
            "missing or oversized local evidence")
    return path.read_text(encoding="utf-8")


def single(lines, prefix):
    found = [v for v in lines if v.startswith(prefix)]
    require(len(found) == 1, "missing or repeated " + prefix)
    return found[0]


def failure(main, stages, request):
    """Join two extracts by digest, then order by original kernel log line."""
    by_number = {}
    for extract in (main, stages):
        rows = extract.splitlines()
        require(single(rows, "kmsg ") ==
                "kmsg 314452 324f4a64913e00ab924920e4f56578712a0eae1d5cda833e587b8a2f6c6d5d91 lines 3051 gzip False",
                "unrelated log")
        last = 0
        for row in rows:
            m = re.fullmatch(r"(\d+) (.*)", row)
            if m:
                index = int(m[1])
                require(last < index <= 3051 and index not in by_number, "extract order")
                by_number[index] = m[2]
                last = index
    events = [by_number[n] for n in sorted(by_number)]
    expected = [
        "Boot command: boot-recovery", "--prompt_and_wipe_data", "--reason=fs_mgr_mount_all",
        "Load bootconfig: 1022 bytes 71 nodes", "init: init first stage started!",
        "F2FS-fs (sda21): Mounted with checkpoint version",
        *(["device-mapper: verity: sha256 using implementation"] * 8),
        "init: init second stage started!", "vdc: Waited 0ms for vold",
        "Keystore createOperation returned service specific error: -38",
        "vold: decryptWithKeystoreKey failed", "vold: retrieveOrGenerateKey failed, try backup",
        "cryptfs mountFstab /dev/block/bootdevice/by-name/userdata /data false  Failed:",
    ]
    errors = [row for row in events if "createOperation returned" in row]
    require(len(errors) == 1 and errors[0].endswith("error: -38"), "unexpected error code")
    tokens = dict.fromkeys(expected)
    actual = [s for event in events for s in tokens if s in event]
    require(actual == expected, "incomplete or reordered Android events")
    rows = request.splitlines()
    require(single(rows, "command ") == "command boot-recovery" and
            single(rows, "BCB recovery args ") == "BCB recovery args 58 terminated True nonzero tail False" and
            [s[6:] for s in rows if s.startswith("field ")] ==
            ["recovery", "--prompt_and_wipe_data", "--reason=fs_mgr_mount_all"], "different recovery request")


SYSTEM = ("/", "/system_ext", "/product", "/vendor", "/vendor_dlkm",
          "/system_dlkm", "/odm", "/mi_ext")


def native(report, properties):
    rows = report.splitlines()
    mandatory = (
        "muyu HyperOS OS2.0.107.0.VOYCNXM Android 15 A orange user 0 boot complete",
        "kernel 6.1.75-android14-11-ge82e02537794-mi", "SELinux Enforcing",
        "encrypted encrypted file", "veritymode eio", "vbmeta algorithm sha256",
        "vbmeta size 12928", "vbmeta digest matches", "default routes 0",
        "OTA com.android.updater absent for user 0", "ANDROID_DETAILS_OK",
    )
    require(all(rows.count(s) == 1 for s in mandatory) and rows[-1] == mandatory[-1], "ADB control")
    for row in rows:
        require(row in mandatory or row.startswith(("mounted ", "update_engine process ", "snapshot status ",
                                                   "  USB powered: ", "  status: ", "  level: ", "  temperature: ")),
                "unexpected ADB evidence")
    mounts = [s for s in rows if s.startswith("mounted ")]
    require(sorted(mounts) == sorted(["mounted " + v + " erofs ro" for v in SYSTEM] +
                                     ["mounted /data f2fs rw"]), "A mounts")
    props = json.loads(properties)
    require(isinstance(props, str), "property capture")
    for name, value in {
        "ro.boot.slot_suffix": "_a", "ro.boot.verifiedbootstate": "orange",
        "ro.boot.vbmeta.device_state": "unlocked", "ro.boot.vbmeta.avb_version": "1.2",
        "ro.boot.veritymode": "eio", "ro.crypto.state": "encrypted",
        "ro.crypto.type": "file", "ro.crypto.metadata.enabled": "true",
        "ro.build.version.security_patch": "2025-04-01",
        "ro.vendor.build.security_patch": "2025-04-01",
    }.items():
        require(single(props.splitlines(), name + "=") == name + "=" + value, "A property")


def slots(states):
    expected = [
        ("b", "yes", "6", "yes", "4"), ("a", "no", "7", "yes", "4"),
        ("a", "yes", "6", "yes", "4"), ("b", "yes", "6", "no", "7"),
    ]
    keys = ("current-slot", "slot-successful:a", "slot-retry-count:a",
            "slot-successful:b", "slot-retry-count:b")
    require(len(states) == len(expected), "Fastboot phases")
    for s, values in zip(states, expected):
        require(isinstance(s, dict), "Fastboot record")
        require(tuple(s.get(key) for key in keys) == values, "Fastboot sequence")
        require(all(s.get(k) == v for k, v in {
            "product": "muyu", "unlocked": "yes", "slot-unbootable:a": "no",
            "slot-unbootable:b": "no", "snapshot-update-status": "none",
        }.items()), "Fastboot control")


def returned(health, bcb):
    lines = health.splitlines()
    require(lines[:1] == lines[-1:] == ["confirmed B / #11"] and
            lines[8:13] == ["0-7", "running", "0", "wifi:connected", "1"], "production B")
    counters = [line.split() for line in lines if line.startswith("[/dev/sda33].")]
    require(counters == [["[/dev/sda33]." + field + "_errs", "0"]
                         for field in ("write_io", "read_io", "flush_io", "corruption", "generation")],
            "Btrfs health")
    for report in (lines, bcb.splitlines()):
        require(single(report, "command ") == "command bootonce-bootloader" and
                single(report, "virtual-ab ") == "virtual-ab v2 NONE", "return mode")
    require(single(bcb.splitlines(), "BCB recovery args ") ==
            "BCB recovery args 0 terminated True nonzero tail False" and
            not any(line.startswith("field ") for line in bcb.splitlines()), "recovery request")


def boot_header(path, pin):
    """Decode the *outer* v4 header only. This is not a KeyMint measurement."""
    require(path.is_file() and not path.is_symlink() and path.stat().st_size <= 96 * 1024**2,
            "boot image source")
    with path.open("rb") as f:
        header = f.read(4096)
        h = sha256(header)
        for block in iter(lambda: f.read(1024**2), b""):
            h.update(block)
    require(h.hexdigest() == pin and header[:8] == b"ANDROID!", "wrong boot image")
    kernel, ramdisk, v, size = struct.unpack_from("<4I", header, 8)
    require(kernel and not ramdisk and size == 1584 and
            struct.unpack_from("<I", header, 40)[0] == 4, "header version")
    return (v >> 25, (v >> 18) & 127, (v >> 11) & 127, 2000 + ((v >> 4) & 127), v & 15)


def audit(p, boot_a):
    checks = p / "checks"
    control = p / "native"
    failure(*(read(checks / name) for name in ("mount-error.txt", "boot-stages.txt", "reason.txt")))
    props = read(control / "native-public-props.json")
    for name in ("desktop.txt", "desktop-second.txt"):
        native(read(control / name), props)
    slots([json.loads(read(control / (phase + ".json")))
           for phase in ("before-a", "selected-a", "before-b", "selected-b")])
    bcb = read(control / "live/bcb.txt")
    require(bcb == read(control / "success/bcb-after.txt"), "return BCB")
    returned(read(control / "live/health.txt"), bcb)
    returned(read(control / "success/health-after.txt"), bcb)
    require(boot_header(boot_a, "b25b2e9917a13b7eec38025e24963d858e222f16faee676e284bf0d57ca56976")
            == (14, 0, 0, 2025, 4), "A header")
    require(boot_header(p / "first/ram45.img", "d78775cd60a7a97f869d7c7444fd90687a13a3d6553e5f7b29e8c8bafe169d44")
            == (14, 0, 0, 2026, 10), "menu header")
    print("RAM / 45: stage 2, createOperation -38, /data mount failed, recovery prompt")
    print("Native A: boot complete, eight EROFS volumes, encrypted /data rw, updater absent for user 0")
    print("Returned to B #11 via Fastboot. No remaining recovery arguments.")
    print("Outer headers: A 2025-04, RAM / 45 2026-10. Cause undetermined.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence", type=Path)
    parser.add_argument("boot_a", type=Path)
    args = parser.parse_args()
    try:
        audit(args.evidence, args.boot_a)
    except (ValueError, OSError, struct.error, TypeError):
        raise SystemExit("Incomplete or inconsistent capture. No result.") from None
