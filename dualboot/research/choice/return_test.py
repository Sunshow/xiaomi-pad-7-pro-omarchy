# SPDX-License-Identifier: MIT
"""QEMU only. Repeat the boot picker in one VM after GKI has taken control."""
import hashlib
from pathlib import Path
import shutil
import subprocess
import sys
from prepare import PINS, check

case, name = sys.argv[1:]
if case not in ("guest", "reset") or not name.isalnum():
    raise ValueError("case or output")
check(PINS)
check({"init.c": "a979dae12b40beeafa8f27d6790f03cf42ee818e98afaeddfebd505aa58056b5",
       "prepare.py": "ab258a75c96140aa69042248c1e489a926669ea94df1fbe2ad0e47b9b013439e",
       "exercise.py": "013a5c74bda3485bd4cf9d22d0fc94b2847475ce6a509728d6f227c382c05123",
       "virtual_panel.efi": "a7624c4612cfa57fbb1ba151dc7486d188dc9c280068b58e58c4fc8621701f09",
       "synthetic.efi": "24748ee6b2981a0ab4bc500d72b96eb36f56278ebfb4f4bbfc3eee1307a3a779"})


def once(text, before, after):
    if text.count(before) != 1:
        raise ValueError(before)
    return text.replace(before, after)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


out = Path(name)/"dual"
out.mkdir(parents=True)
for f in list(PINS) + ["virtual_panel.efi", "synthetic.efi", "prepare.py"]:
    if not Path(f).is_absolute():
        shutil.copyfile(f, out/f)
source = Path("exercise.py").read_text()
if case == "guest":
    # This PID 1 only enters reboot under the artificial QEMU profile. There
    # is no module loader, Android userspace, persistent device or menu state.
    text = '#include <sys/reboot.h>\n' + Path("init.c").read_text()
    text = once(text, "\tfor (;;)", r'''
    if (contains(cfg, "androidboot.hardware = \"muyu-lab\"\n") &&
        contains(cfg, "androidboot.slot_suffix = \"_a\"\n") &&
        contains(cmd, "earlycon=pl011,0x09000000") &&
        !strstr(cmd, "slot_suffix") && access("/lab-vendor", F_OK) == 0) {
        dprintf(1, "MUYU-LAB guest restart\n");
        reboot(RB_AUTOBOOT);
        dprintf(1, "MUYU-LAB reboot returned\n");
    }
    for (;;)''')
    (out/"restart.c").write_text(text)
    subprocess.run(["gcc", "-std=gnu11", "-Wall", "-Wextra", "-Werror", "-Os", "-static", "-s",
                    "restart.c", "-o", "lab-init"], cwd=out, check=True)
    build = (out/"prepare.py").read_text().replace(PINS["lab-init"], digest(out/"lab-init"))
    (out/"prepare.py").write_text(build)
    subprocess.run([sys.executable, "-Bu", "prepare.py"], cwd=out, check=True)
    source = once(source, "24748ee6b2981a0ab4bc500d72b96eb36f56278ebfb4f4bbfc3eee1307a3a779",
                  digest(out/"synthetic.efi"))

source = once(source, '"-no-reboot",', '')
source = once(source, '                pc = start_pc', '                f.seek(trace_at)\n                pc = start_pc')
trigger = ('wait("MUYU-LAB guest restart")' if case == "guest" else 'command("system_reset")')
source = once(source, '            else:\n                linux()', '''
                trace_at = (wd/"trace").stat().st_size
                TRIGGER
                wait("muyu: picker 3200x2136 timeout 15", 35)
                start = time.monotonic()
                frame("again")
                wait("muyu: start 0", 24)
                require(time.monotonic()-start >= 14.7, "second timer")
                linux()
                events = serial.read_bytes()
                require(events.count(b"muyu: picker") == 2 and b"reboot returned" not in events,
                        "unexpected return behavior")
            else:
                raise ValueError("expected GKI")'''.replace('TRIGGER', trigger))
source = once(source, '== int(case != "android")', '== 1')
source = once(source, 'print("PASS", case)', 'print("PASS", "GKI -> '+case+' -> menu -> Linux #M23")')
(out/"run.py").write_text(source)
subprocess.run([sys.executable, "-Bu", "run.py", "android", "second"], cwd=out, check=True, timeout=110)
