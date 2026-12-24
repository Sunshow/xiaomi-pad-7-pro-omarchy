# SPDX-License-Identifier: MIT
"""Interrupt QEMU after GKI starts and before PID 1. Only use the lab machine."""
from pathlib import Path
import subprocess
import sys
from prepare import PINS, check

check(PINS)
root = Path("mode-emptyplain/dual")
check({str(root/"run.py"): "2a3ab766672aca90674a9975777bd6dfbcff8f1db5fe9432552c4d52386cc4b8",
       str(root/"prepare.py"): "51908d84b8e9ce70d2da05137476873fc60ddbe7e9e4fca748d5404e161bca88",
       str(root/"synthetic.efi"): "1906510bd0bd8d7c8660bef2dca43c3c7e23f6035721a684e2616e5ff7d7204d"})
source = (root/"run.py").read_text()


def edit(a, b):
    global source
    if source.count(a) != 1:
        raise ValueError(a)
    source = source.replace(a, b)


edit('"-no-reboot",', '')
edit("                pc = start_pc", "                f.seek(trace_at)\n                pc = start_pc")
start = source.index('            if case == "android":\n                for text in [')
end = source.index('        finally:', start)
source = source[:start] + r'''            require(case == "android", "expected QEMU GKI")
            wait("vm: start GKI", 20)
            wait("Booting Linux on physical CPU", 15)
            wait("Load bootconfig: 865 bytes", 15)
            command("stop")
            first = serial.read_bytes()
            require(b"Run /init" not in first and b"MUYU-LAB" not in first and
                    b"Kernel panic" not in first and b"muyu: start 0" not in first, "reset too late")
            trace_at = (wd/"trace").stat().st_size
            print("GKI running, PID 1 not launched at last log. QMP reset.")
            command("system_reset")
            command("cont")
            wait("muyu: picker 3200x2136 timeout 15", 35)
            start = time.monotonic()
            frame("again")
            require((out/"default.png").read_bytes() == (out/"again.png").read_bytes(), "menu changed")
            wait("muyu: start 0", 24)
            require(time.monotonic()-start >= 14.7, "short second timer")
            linux()
            events = serial.read_bytes()
            require(all(events.count(k) == v for k, v in [
                    (b"muyu: picker", 2), (b"muyu: start 4", 1), (b"muyu: start 0", 1),
                    (b"vm: start GKI", 1), (b"MUYU-LAB", 0), (b"Kernel panic", 0)]) and
                    snapshot(FB+0x1b00000, 4) == b"7SXE", "unexpected return")
            print("PASS GKI bootconfig -> QMP reset -> same menu -> #M23 /init")
''' + source[end:]
with (root/"interrupt.py").open("x") as f:
    f.write(source)
subprocess.run([sys.executable, "-Bu", "interrupt.py", "android", "interrupted"],
               cwd=root, check=True, timeout=112)
