# SPDX-License-Identifier: MIT
"""Check recorded VM results. Never run a guest or touch a device."""
from hashlib import sha256
from pathlib import Path
import re
import sys

ORDINARY = ("MUYU-STAGE force=0 initRecovery=0 fsRecovery=0 mode=0 modules=modules.load "
            "fstab=Q cfg=a early=a later=a current=a active=b sources=1")
FILES = "MUYU-FILES fstab=12215 modules=1941 equal=1"
GROUPS = {"vendor": ("ordinary", "charger", "recovery", "duplicate", "cmdline"),
          "prefilled": ("prefilled", "missing-source", "wrong-source"), "cross": ("match", "stale")}
ACCEPT = {"ordinary", "prefilled", "match", "stale"}


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def review(label, vm, serial):
    # These are stdout, serial and QMP results for the same case. Linux
    # readback is in the second kernel's log via QMP, not the GKI console.
    good = label in ACCEPT
    require(len(re.findall(r"^UNIXNU: muyu: picker ", serial, re.M)) == 2, "picker count")
    require("Kernel panic" not in vm+serial and "Traceback" not in vm, "fault")
    require(vm.count("confirmed #M30 banner, notes, /init") == 1, "linux")
    require(serial.count("UNIXNU: muyu: start 0") == 1, "default")
    require(vm.count("PASS refused before load -> menu -> #M30 /init") == int(not good), "return")
    require(serial.count("vm: refused before load") == int(not good), "refusal")
    require(serial.count("vm: arm64 Image handoff") == int(good), "handoff")
    require(serial.count("MUYU-STAGE ") == int(good) and serial.count("MUYU-FILES ") == int(good), "guest count")
    require(serial.count("picker 3200x2136 timeout 0") == int(not good), "paused picker")
    require(serial.count("picker 3200x2136 timeout 15") == 1+int(good), "timer")
    if good:
        require(ORDINARY in serial.splitlines() and ORDINARY in vm.splitlines(), "split selection")
        require(FILES in serial.splitlines(), "wrong archive")
        for marker in ("PASS full B window before handoff", "PASS 12 allocations avoided",
                       "PASS vendor fstab and ordinary module list", "PASS native-protect a -> menu"):
            require(vm.count(marker) == 1, marker)
    else:
        require("vm: begin GKI" not in serial and serial.count("vm: scratch released") == 1, "early exit")
    if label in GROUPS["prefilled"]:
        require("8 511 488 bytes free" in vm, "capacity")
    if label in GROUPS["cross"]:
        require(serial.count("MUYU QEMU sender status=0") == 1, "sender")
        require(vm.count("Message still present at picker") == 1, "lost pmsg")
        expected = "0" if label == "match" else "5"
        require(re.findall(r"^Linux readback (.*)$", vm, re.M) == [expected], "wrong message result")


def check(root):
    modes = (root/"record/modes.log").read_text().splitlines()
    require(len(modes) == 32 and len({line.split()[1] for line in modes}) == 32, "mode count")
    require([r for r in modes if r.endswith("ordinary_A=1")] ==
            ["PASS ordinary-a "+ORDINARY+" ordinary_A=1"], "mode ambiguity")
    require("PASS a "+ORDINARY in (root.parent/"m26/stage/stage.log").read_text().splitlines(), "mount input")
    require("MOUNT a logical=a firmware=a current=a mismatch=0" in
            (root.parent/"m26/mapping/mount.log").read_text().splitlines(), "mount reference")
    path = root/"vendor32"
    for group, labels in GROUPS.items():
        sections = re.split(r"^QEMU ([-a-z]+) ", (path/(group+".log")).read_text(), flags=re.M)
        require(tuple(sections[1::2]) == labels, "case order")
        for label, output in zip(labels, sections[2::2]):
            entries = (path/label/"manifest").read_text().splitlines()
            manifest = {name: digest for digest, name in (l.split() for l in entries)}
            require(len(manifest) == len(entries), "duplicate manifest row")
            serial = (path/label/"serial.log").read_bytes()
            require(sha256(serial).hexdigest() == manifest["result/serial.log"], "serial")
            require("readback muyu/Lab.efi "+manifest["synthetic.efi"] in output, "EFI")
            text = serial.decode(errors="replace")
            review(label, output, text)
            print("PASS", group, label)
            if label == "match":
                for bad, badtext in [
                    (output.replace("Linux readback 0", "Linux readback 5"), text),
                    (output, text.replace("current=a", "current=b")),
                    (output, text.replace("equal=1", "equal=0")),
                    (output, text.replace("MUYU QEMU sender status=0", "")),
                    (output, text+"\n"+ORDINARY+"\n"),
                    (output.replace("Message still present at picker", ""), text),
                    (output+"\nKernel panic", text),
                ]:
                    try:
                        review(label, bad, badtext)
                    except ValueError:
                        continue
                    raise ValueError("accepted a broken control")
                print("PASS 7 adverse replay controls")
    print("PASS 32 mode fixtures and 10 menu paths. No hardware inference.")


if __name__ == "__main__":
    check(Path(sys.argv[1]))
