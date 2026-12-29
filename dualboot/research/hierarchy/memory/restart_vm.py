# SPDX-License-Identifier: MIT
"""Guest-initiated reboot and early interruption, 5 GiB QEMU virt only."""
from pathlib import Path
from hashlib import sha256
import subprocess
import sys

from menu import check, once, pin, build

# Restrict the restart syscall to PID 1 in our synthetic QEMU guest.
REQUEST = r'''
    if (getpid() == 1 && !access("/lab-vendor", F_OK) &&
        !access("/first_stage_ramdisk/fstab.qcom", F_OK) &&
        contains(cmd, "earlycon=pl011,0x09000000") && contains(cmd, "lab.pad=zzzz") &&
        !strstr(cmd, "slot_suffix") && contains(cfg, "androidboot.lab6 = \"1\"\n") &&
        contains(cfg, "androidboot.slot_suffix = \"_a\"\n")) {
        dprintf(1, "MUYU-LAB guest restart\n");
        reboot(RB_AUTOBOOT);
        dprintf(1, "MUYU-LAB reboot returned\n");
    }
'''


def compile_init():
    check(Path.cwd().name == "stage26" and Path.cwd().parent.name == "test30" and
          Path("/.dockerenv").is_file() and Path("/tmp") in Path.cwd().parents, "isolated VM only")
    pin(Path("/usr/bin/g++"), "9a03d440b5bab3db91104ff5d687f69c1d2035d350689e743bc679d8b2136407")
    source = pin(Path("test30.cc"), "2765c85d84802bd3bcebf22a586b99f15b71eeaaf7fc069c7c2e660f666fd6bf")
    path = Path("guest-init")
    check(not path.exists(), "fresh output required")
    code = once(source.decode(), "\tfor (;;)", REQUEST + "\tfor (;;)")
    Path("guest-restart.cc").write_text("#include <sys/reboot.h>\n" + code)
    subprocess.run(["/usr/bin/g++", "-std=c++17", "-Os", "-Wall", "-Wextra", "-Werror",
                    "-static", "-s", "guest-restart.cc", "-o", path], check=True)
    print("guest-init", path.stat().st_size, sha256(path.read_bytes()).hexdigest())


def restart(case):
    check(case in ("early", "guest"), "unknown case")
    wd = build("busy", "30", case)
    script = (wd/"run.py").read_text()
    if case == "guest":
        # The guest may restart immediately. Only read original bytes before
        # handoff here. Separate externally reset runs also sample at PID 1.
        a = script.index('            command("stop")\n            require(snapshot(src, n)==original')
        b = script.index('            ranges = re.findall', a)
        script = script[:a]+script[b:]
        a = script.index('            print("PASS 12 allocations')
        b = script.index('            wait("muyu: picker 3200x2136 timeout 15", 35)', a)
        script = script[:a]+'''            print("PASS 12 allocations and early/late checks before guest reboot")
            wait("MUYU-LAB guest restart", 6)
            wait("Restarting system", 8)
            require(b"MUYU-LAB reboot returned" not in serial.read_bytes(), "reboot failure")
''' + script[b:]
        check("system_reset" not in script, "QMP reset on guest path")
    else:
        a = script.index('            wait("MUYU-LAB cfgA=')
        b = script.index('            command("system_reset")', a)
        script = script[:a]+'''            command("stop")
            data = serial.read_bytes()
            require(b"Run /init as init process" not in data and b"MUYU-STAGE" not in data,
                    "already ran user process")
            require(snapshot(src,n) == original, "original B damaged before init")
            trace_at = (wd/"trace").stat().st_size
            print("PASS interrupt after bootconfig, before /init")
''' + script[b:]
        script = once(script, '            command("system_reset")',
                      '            command("system_reset")\n            command("cont")')
        script = script.replace('print("PASS native-protect", suffix,', 'print("PASS early interruption",')
    (wd/"restart.py").write_text(script)
    subprocess.run([sys.executable, "-Bu", "restart.py", "android", "result"],
                   cwd=wd, check=True, timeout=140)


if __name__ == "__main__":
    if sys.argv[1:] == ["prepare"]:
        compile_init()
    else:
        restart(*sys.argv[1:])
