# SPDX-License-Identifier: MIT
"""Cross-check archived simulator output and terminal summaries without running a VM."""
from pathlib import Path
from hashlib import sha256
import re
import sys

FILES = {
    "default": "799508688c7e623275204ca0f702dc1998ef9dba7513a4348c6e64d983bf5994",
    "android": "0db6164a375f829c555560c0de5e29a93466937cfe4ffcd4b51a1a67a51720c9",
    "confirm": "39eb88561d3f92d51f9814bf133d947f2d53ca27ac222f178a454c5e4973a807",
}
CASES = ["plain23", "plain30", "busy30", "busy30early", "busy30guest"]
ABORTS = ["bad-copy", "busy-image", "busy-rd", "busy-tree", "image-crc", "short-map", "bad-pair"]


def expect(ok, why):
    if not ok:
        raise ValueError(why)


def check(root, name):
    guard = name.startswith("guard-")
    folder = root/name/"dual/result"
    for key, digest in FILES.items():
        expect(sha256((folder/(key+".png")).read_bytes()).hexdigest() == digest, name+" screen")
    serial = (folder/"serial.log").read_text()
    output = (root/(name+".log")).read_text()
    version = "23" if name == "plain23" else "30"
    expect("Traceback" not in output and "Kernel panic" not in serial and
           output.count("confirmed #M"+version+" banner, notes, /init") == 1 and
           output.count("-> #M"+version+" /init") == 1, name+" return")
    if version == "30":
        expect(output.count("PASS #M30 retained 192 B, cleared 1856 B at report") == 1, "scratch")
    expect(re.findall("muyu: start ([0-9])", serial) == ["4", "0"], name+" start")
    expect(re.findall("muyu: picker 3200x2136 timeout ([0-9]+)", serial) ==
           ["15", "0" if guard else "15"], name+" timeout")
    if guard:
        case = name[6:]
        code = "E" if case.startswith("busy-") else "5" if case == "short-map" else "21"
        expect(("("+code+") Read: Success /") in serial and
               (case+", input B intact and all three ranges reclaimed") in serial and
               "vm: scratch released" in serial and "arm64 Image handoff" not in serial and
               "MUYU-STAGE" not in serial and (folder/"failed.png").is_file(), name+" abort")
        return
    expect((folder/"default.png").read_bytes() == (folder/"again.png").read_bytes(), "menu changed")
    expect("QMP verified arm64 Image and zero extension 35817984 36503552" in output and
           "QMP match: source B, target A, original and destination trees" in output, "memory")
    if name.endswith("early"):
        expect("PASS interrupt after bootconfig, before /init" in output and
               "Run /init as init process" not in serial and "MUYU-STAGE" not in serial, "interruption")
        return
    expect("PASS 12 allocations" in output and serial.count(
        "fstab=Q cfg=a early=a later=a current=a active=b sources=1") == 1, name+" stage")
    expect(("original B preserved through PID 1" in output) == (not name.endswith("guest")), "sampling")
    expect(serial.count("reboot: Restarting system") == serial.count("MUYU-LAB guest restart")
           == int(name.endswith("guest")), name+" guest reset")


if __name__ == "__main__":
    for scenario in CASES+["guard-"+k for k in ABORTS]:
        check(Path(sys.argv[1]), scenario)
    print("PASS 5 VM returns, 7 early failures, 12 Linux /init, 11 M30 clean reports")
