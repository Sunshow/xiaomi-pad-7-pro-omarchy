# SPDX-License-Identifier: MIT
"""Measure what the stock GKI sees after EFI. Only synthetic QEMU data."""
from hashlib import sha256
from pathlib import Path
import shutil
import subprocess
import sys

from prepare import PINS, check

# Every command line and DT is synthetic. Never accept an external argument.
SERIAL = "console=ttyAMA0 earlycon=pl011,0x09000000 loglevel=7"
DT = SERIAL + " muyu_dt=1 androidboot.force_normal_boot=1"
CHARGE = SERIAL + " muyu_dt=1 androidboot.mode=charger"
EFI = SERIAL + " muyu_efi=1"
# Fixture: chosen/bootargs, EFI load options, extra bootconfig entry.
CASES = {
    "replace": (DT, EFI, ""),
    "empty": (DT, None, ""),
    "emptycharge": (CHARGE, None, ""),
    "emptyplain": (SERIAL + " muyu_dt=1", None, ""),
    "emptyclash": (SERIAL + " muyu_dt=1 androidboot.slot_suffix=_b", None, ""),
    "forward": (DT, DT, ""),
    "charger": (CHARGE, CHARGE, ""),
    "cfgforce": (SERIAL, EFI, 'androidboot.force_normal_boot = "1"\n'),
    "cfgcharge": (SERIAL, EFI, 'androidboot.mode = "charger"\n'),
    "clash": (DT, EFI + " androidboot.slot_suffix=_b", ""),
}


def once(src, key, new):
    if src.count(key) != 1:
        raise ValueError(key)
    return src.replace(key, new)


def digest(file):
    return sha256(file.read_bytes()).hexdigest()


def build_init(wd):
    from check_slot_consumers import excerpt, function
    android = Path("first_stage_init.cpp").read_text()
    fs = Path("boot_config.cpp").read_text()
    template = Path("init.c").read_text()
    # Only the module selection predicates. Model IsRecoveryMode both ways.
    test = excerpt(android, "/*", "*/") + "*/\n"
    test += "#include <string>\n#include <algorithm>\n#include <functional>\n#include <utility>\n"
    test += excerpt(android, "enum class BootMode", "void FreeRamdisk(")
    test += "static bool recovery;\nstatic bool IsRecoveryMode() { return recovery; }\n"
    test += function(android, "bool ForceNormalBoot(")
    test += excerpt(android, "static bool IsChargerMode(", "static std::unique_ptr<FirstStageMount>")
    test += excerpt(fs, "/*", "*/") + "*/\n"
    test += excerpt(fs, "void ImportKernelCmdlineFromString(", "void ImportKernelCmdline(")
    test += r'''
static void modes() {
    std::string s(cmd);
    if (s.size() && s.back() == '\n') s.pop_back();
    std::string dt, efi, slot;
    bool a = GetKernelCmdlineFromString(s, "muyu_dt", &dt);
    bool b = GetKernelCmdlineFromString(s, "muyu_efi", &efi);
    bool conflict = GetKernelCmdlineFromString(s, "androidboot.slot_suffix", &slot);
    recovery = false;
    auto ordinary = GetBootMode(s, cfg);
    recovery = true;
    auto rescue = GetBootMode(s, cfg);
    dprintf(1, "MUYU-MODE dt=%d efi=%d force=%d normal=%d recovery=%d cmdSlot=%d\n",
            a && dt=="1", b && efi=="1", ForceNormalBoot(s, cfg),
            int(ordinary), int(rescue), int(conflict));
}
'''
    template = once(template, "int main(void)", test + "\nint main(void)")
    template = once(template, 'dprintf(1, "MUYU-LAB cfgA=', 'modes();\n\t\tdprintf(1, "MUYU-LAB cfgA=')
    (wd/"modes.cc").write_text(template)
    subprocess.run(["g++", "-std=c++17", "-Wall", "-Wextra", "-Werror", "-Os", "-static",
                    "-s", "modes.cc", "-o", "lab-init"], cwd=wd, check=True)


def build(case):
    check(PINS)
    check({"init.c": "a979dae12b40beeafa8f27d6790f03cf42ee818e98afaeddfebd505aa58056b5",
           "check_slot_consumers.py": "3b9346d250e0e54ff11bfc0df81ee5d95142345dab706e4cc98f171e5c45b691",
           "prepare.py": "ab258a75c96140aa69042248c1e489a926669ea94df1fbe2ad0e47b9b013439e",
           "exercise.py": "013a5c74bda3485bd4cf9d22d0fc94b2847475ce6a509728d6f227c382c05123",
           "boot_config.cpp": "5576a474d7f7061902445d91c263aa599a29af6841e526315d857b7e22d31ef3",
           "first_stage_init.cpp": "fc3715048505b96e82c0868985b158f773dbe46973cbc35b7a21d9a3c7b98b57",
           "/usr/bin/fdtput": "bd712844d309ce60557a024ce5781a5e83c7291e7fc9e34df94740a32295637f",
           "/usr/bin/fdtget": "277e430e7413cc3639fd01234b1677801bb88701ae51baf867d613809d10f8f0"})
    chosen, options, extra = CASES[case]
    wd = Path("mode-"+case)/"dual"
    wd.mkdir(parents=True)
    for f in PINS:
        if not Path(f).is_absolute():
            shutil.copyfile(f, wd/f)
    build_init(wd)
    tree = wd/"virt-el2.dtb"
    subprocess.run(["/usr/bin/fdtput", "-t", "s", tree, "/chosen", "bootargs", chosen], check=True)
    if subprocess.check_output(["/usr/bin/fdtget", tree, "/chosen", "bootargs"]).decode() != chosen+"\n":
        raise ValueError("chosen")
    app = (wd/"lab.c").read_text()
    if options is None:
        app = once(app, '    static CHAR16 args[] = L"'+SERIAL+'";', "")
        app = once(app, "loaded->LoadOptions = args;", "loaded->LoadOptions = NULL;")
        app = once(app, "loaded->LoadOptionsSize = sizeof(args);", "loaded->LoadOptionsSize = 0;")
    else:
        app = once(app, SERIAL, options)
    (wd/"lab.c").write_text(app)
    builder = Path("prepare.py").read_text()
    for name in ("lab-init", "lab.c", "virt-el2.dtb"):
        builder = once(builder, PINS[name], digest(wd/name))
    builder = once(builder, '    footer = cfg +', '    cfg = (cfg.rstrip(b"\\n")+b"\\n"+' +
                   repr(extra.encode()) + ').ljust(865, b"\\n")\n    footer = cfg +')
    (wd/"prepare.py").write_text(builder)
    subprocess.run([sys.executable, "-Bu", "prepare.py"], cwd=wd, check=True)
    run = once(Path("exercise.py").read_text(),
               "24748ee6b2981a0ab4bc500d72b96eb36f56278ebfb4f4bbfc3eee1307a3a779",
               digest(wd/"synthetic.efi"))
    run = once(run, '"MUYU-LAB cfgA=1 cfgB=0 cmdA=0 cmdB=0 normal=0 vendor=1"',
               '"MUYU-MODE dt=", "MUYU-LAB cfgA=1 cfgB=0", "vendor=1"')
    (wd/"run.py").write_text(run)
    subprocess.run([sys.executable, "-Bu", "run.py", "android", "result"], cwd=wd, check=True, timeout=70)
    log = (wd/"result/serial.log").read_text()
    verify(case, log)
    for marker in ["MUYU-MODE ", "MUYU-LAB cfgA="]:
        line, = [s for s in log.splitlines() if s.startswith(marker)]
        print(case, line)


# Expected output of the pinned kernel, before considering any real deployment.
EXPECTED = {
    "replace": (0, 1, 0, 0, 1, 0),
    "empty": (1, 0, 1, 0, 0, 0),
    "emptycharge": (1, 0, 0, 2, 2, 0),
    "emptyplain": (1, 0, 0, 0, 1, 0),
    "emptyclash": (1, 0, 0, 0, 1, 1),
    "forward": (1, 0, 1, 0, 0, 0),
    "charger": (1, 0, 0, 2, 2, 0),
    "cfgforce": (0, 1, 1, 0, 0, 0),
    "cfgcharge": (0, 1, 0, 2, 2, 0),
    "clash": (0, 1, 0, 0, 1, 1),
}


def verify(case, log):
    expected = EXPECTED[case]
    mode = "MUYU-MODE dt=%d efi=%d force=%d normal=%d recovery=%d cmdSlot=%d" % expected
    lab = "MUYU-LAB cfgA=1 cfgB=0 cmdA=0 cmdB=%d normal=%d vendor=1" % (
        expected[-1], int(case == "cfgforce"))
    for prefix, line in (("MUYU-MODE ", mode), ("MUYU-LAB ", lab)):
        if [s for s in log.splitlines() if s.startswith(prefix)] != [line]:
            raise ValueError((case, prefix))
    if log.count("vm: start GKI") != 1 or "Kernel panic" in log:
        raise ValueError(case)


if __name__ == "__main__":
    if sys.argv[1:] == ["--verify"]:
        if CASES.keys() != EXPECTED.keys():
            raise ValueError("case coverage")
        for label in CASES:
            verify(label, (Path("mode-"+label)/"dual/result/serial.log").read_text())
            print("PASS", label)
    else:
        build(sys.argv[1])
