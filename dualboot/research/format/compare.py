# SPDX-License-Identifier: MIT
"""Compare raw flags with the GKI's cooked bootconfig in a diskless test VM."""
from hashlib import sha256
from pathlib import Path
import re
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory

PINS = {
    "diskless.py": "8953db37a4bd5b4290de7faefc992a11405c3f228645a763a2af3805c641d0c5",
    "prepare.py": "ab258a75c96140aa69042248c1e489a926669ea94df1fbe2ad0e47b9b013439e",
    "modes.py": "6b3f4f93802b4bbe67b2615f02c18562937f51c09e4ee4ec4897e8dcc9fcc31e",
    "check_slot_consumers.py": "3b9346d250e0e54ff11bfc0df81ee5d95142345dab706e4cc98f171e5c45b691",
    "init.c": "a979dae12b40beeafa8f27d6790f03cf42ee818e98afaeddfebd505aa58056b5",
    "first_stage_init.cpp": "fc3715048505b96e82c0868985b158f773dbe46973cbc35b7a21d9a3c7b98b57",
    "boot_config.cpp": "5576a474d7f7061902445d91c263aa599a29af6841e526315d857b7e22d31ef3",
    "measure.h": "ec6519c0c365c24da2fb6b48de78a31c330ca6a1656093a956e32e06dccb08b0",
    "parts.h": "8d6782ecf7454bc24791b0b80c173f3a9be054eae8ada5957a17973298debd79",
    "flags.h": "d3ba61b995acf35b5520b7f77dd4fd2297b5c2d6ef310f0031f3867299692492",
    "observed.c": "c5e0052f023b8a48f04c206a14f5a0219d11e7f1b4ae48e1dce8834ec472f29c",
}

# Fixed test cases only. These strings do not come from a physical tablet.
CASES = {
    "plain-1": ("1", "0587", 1),
    "plain-0": ("0", "0583", 0),
    "double-1": ('"1"', "0587", 1),
    "single-1": ("'1'", "4583", 1),
    "single-0": ("'0'", "4583", 0),
    "comment-1": ("1 # lab\nlab.flag", "4583", 1),
    "comment-0": ("0 # lab\nlab.flag", "4583", 0),
    "semicolon-1": ("1;\nlab.flag", "4583", 1),
    "semicolon-0": ("0;\nlab.flag", "4583", 0),
}


def setup():
    if not (Path("/.dockerenv").is_file() and Path("/tmp") in Path.cwd().parents
            and Path.cwd().name == "format25"):
        raise ValueError("disposable test directory required")
    for name, want in PINS.items():
        f = Path(name)
        if f.is_symlink() or sha256(f.read_bytes()).hexdigest() != want:
            raise ValueError(name)
    subprocess.run(["gcc", "-O2", "-Wall", "-Wextra", "-Werror",
                    "-fsanitize=address,undefined", "-fno-sanitize-recover=all",
                    "observed.c", "-o", "observed"], check=True)
    import diskless
    import modes
    kernel = diskless.check_kernel()
    modes.build_init(Path.cwd())
    return kernel, diskless.inputs()


def sample(name, out, kernel, archives):
    import diskless
    import modes
    text, cfgmask, force = CASES[name]
    prefix = modes.SERIAL + " "
    args = (prefix + "bootconfig rdinit=/init muyu_dt=1 lab.pad=").ljust(1436, "p")
    cfg = ("androidboot.hardware = \"muyu-lab\"\n"
           "androidboot.slot_suffix = \"_b\"\n"
           "androidboot.bootdevice = \"lab-device\"\n"
           "androidboot.boot_devices = \"lab-bus\"\n"
           "androidboot.force_normal_boot = " + text + "\n").encode().ljust(865, b"\n")
    raw = subprocess.check_output(["./observed"], input=args.encode()+cfg).decode().strip()
    if raw != f"0801 {cfgmask} 1 {int(cfgmask == '0587')}":
        raise ValueError((name, raw))
    rd = archives + bytes(22336719-len(archives)) + cfg
    rd += struct.pack("<II", len(cfg), sum(cfg)) + b"#BOOTCONFIG\n"
    if len(rd) != 22337604:
        raise ValueError("unexpected synthetic initrd size")
    with TemporaryDirectory() as folder:
        log = diskless.run(Path(folder), kernel, rd, cpu="cortex-a710",
                           el=2, extra=args[len(prefix):])
    (out/(name+".log")).write_bytes(log)
    lines = log.decode(errors="replace").splitlines()
    mode = f"MUYU-MODE dt=1 efi=0 force={force} normal=0 recovery={1-force} cmdSlot=0"
    expected = f"MUYU-LAB cfgA=0 cfgB=1 cmdA=0 cmdB=0 normal={force} vendor=1"
    if [s for s in lines if s.startswith(("MUYU-MODE", "MUYU-LAB"))] != [mode, expected]:
        raise ValueError((name, [s for s in lines if s.startswith("MUYU-")]))
    if any(log.count(v) != 1 for v in [b"Linux version 6.1.75-android14", b"Load bootconfig: 865 bytes",
                                      b"Run /init as init process"]) or re.search(
                                          b"Kernel panic|Initramfs unpacking failed", log):
        raise ValueError(name)
    print(f"PASS {name:12s} raw={raw} GKI force={force} normal=0 recovery={1-force}")
    return raw, force


if __name__ == "__main__":
    if len(sys.argv) != 1:
        raise ValueError("no external samples")
    out = Path("results")
    out.mkdir()
    observations = {}
    kernel, archives = setup()
    for case in CASES:
        raw, result = sample(case, out, kernel, archives)
        observations.setdefault(raw, set()).add(result)
    if observations.get("0801 4583 1 0") != {0, 1}:
        raise ValueError("missing counterexamples")
    print("PASS same raw flags, distinct AOSP ForceNormalBoot decisions")
