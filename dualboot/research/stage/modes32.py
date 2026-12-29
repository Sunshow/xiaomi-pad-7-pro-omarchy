# SPDX-License-Identifier: MIT
"""Cross-check mode, fstab and suffix using an inert PID 1 on diskless QEMU."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import struct


def require(ok, detail):
    if not ok:
        raise ValueError(detail)


# label, file marker(s), bootconfig, command line, expected mode and fstab
CASES = [
    ("ordinary", "", "", "", 0, "Q"),
    ("recovery", "R", "", "", 1, "R"),
    ("recovery-fallback", "RF", "", "", 1, "R"),
    ("sbin", "S", "", "", 0, "R"),
    ("force", "R", "force", "", 0, "R"),
    ("cmd-force", "R", "", "force_normal_boot=1", 0, "R"),
    ("charge", "", "charge", "", 2, "Q"),
    ("charge-modules", "C", "charge", "", 2, "Q"),
    ("cmd-charge", "", "", "mode=charger", 2, "Q"),
    ("charge-recovery", "RC", "charge", "", 2, "R"),
    ("missing-table", "M", "", "", 0, "-"),
    ("tree-b", "T", "", "", 0, "Q"),
    ("property-b", "P", "", "", 0, "Q"),
    ("command-b", "", "", "slot_suffix=_b", 0, "Q"),
    ("command-a", "", "", "slot_suffix=_a", 0, "Q"),
    ("mode-recovery", "", "mode-recovery", "", 0, "Q"),
]


def body(suffix, opt):
    cfg = ["hardware=qcom", "slot_suffix=_"+suffix,
           "force_normal_boot="+str(int(opt == "force")),
           "bootdevice=1d84000.ufshc", "boot_devices=soc/1d84000.ufshc",
           "hardware.sku=lab", "fstab_suffix=default"]
    if opt in ("mode-recovery", "charge"):
        cfg.append("mode="+("charger" if opt == "charge" else "recovery"))
    cfg += [f"lab{i}=1" for i in range(29-len(cfg))]
    b = "".join("androidboot."+x+"\n" for x in cfg).encode().ljust(864, b"\n")+bytes(1)
    require(len(b) == 865 and len(cfg) == 29, "fixture size")
    return b+struct.pack("<II", len(b), sum(b))+b"#BOOTCONFIG\n"


def ordinary_a(observation, *, mode_declared):
    # An offline comparison, not an EFI decision. No recovery/charging hint,
    # module fallback, extra source or inconsistent later suffix is acceptable.
    return (not mode_declared and observation == dict(
        force="0", initRecovery="0", fsRecovery="0", mode="0", modules="modules.load",
        fstab="Q", cfg="a", early="a", later="a", current="a", active="b", sources="1"))


def trial(item, base, kernel, dest):
    import diskless
    ((label, marks, opt, command, mode, table), slot) = item
    name = label+"-"+slot
    files = ["lib/modules/modules.load"]
    if "F" not in marks:
        files.append("lib/modules/modules.load.recovery")
    if "M" not in marks:
        files.append("first_stage_ramdisk/fstab.qcom")
    for key, path in [("R", "system/bin/recovery"), ("S", "sbin/recovery"),
                      ("C", "lib/modules/modules.load.charger"), ("P", "lab-property")]:
        if key in marks:
            files.append(path)
    rows = [(d, 0o40755, b"", 0, 0) for d in (
        "system", "system/bin", "sbin", "lib", "lib/modules", "first_stage_ramdisk")]
    rows += [(f, 0o100400, b"", 0, 0) for f in files]
    if "T" in marks:
        rows.extend([("lab-dt", 0o100400, b"", 0, 0), ("fixture", 0o40755, b"", 0, 0),
                     ("fixture/slot_suffix", 0o100400, b"_b\0", 0, 0)])
    ramdisk = (base+diskless.archive(rows)).ljust(22336719, bytes(1))+body(slot,opt)
    require(len(ramdisk) == 22337604, "archive")
    args = "init=/init bootconfig "
    if command:
        args += "androidboot."+command+" "
    args = (args+"lab.pad=").ljust(1436-len("console=ttyAMA0 earlycon=pl011,0x09000000 loglevel=7 "), "z")
    with TemporaryDirectory() as tmp:
        output = diskless.run(Path(tmp), kernel, ramdisk, cpu="cortex-a710", el=2, extra=args)
    with (dest/(name+".log")).open("xb") as f:
        f.write(output)
    require(all(output.count(v) == 1 for v in (b"Linux version 6.1.75-android14", b"Load bootconfig: 865 bytes",
            b"Run /init as init process", b"MUYU-LAB ", b"MUYU-STAGE ")) and
            not any(v in output for v in (b"Kernel panic", b"unpacking failed", b"Assertion")), name)
    line, = [s for s in output.decode(errors="replace").splitlines() if s.startswith("MUYU-STAGE ")]
    early = "b" if "T" in marks else slot
    later = "b" if marks in ("P", "T") else (command[-1] if command.startswith("slot_suffix=") else slot)
    modules = "modules.load"
    if mode == 1 and "F" not in marks:
        modules += ".recovery"
    if mode == 2 and "C" in marks:
        modules += ".charger"
    sources = 1+int(marks in ("P", "T") or command.startswith("slot_suffix="))
    force = int(opt == "force" or command == "force_normal_boot=1")
    expected = (f"MUYU-STAGE force={force} initRecovery={int('R' in marks)} fsRecovery={int(table=='R')} "
                f"mode={mode} modules={modules} fstab={table} cfg={slot} early={early} later={later} "
                f"current={later} active=b sources={sources}")
    require(line == expected, (name, line, expected))
    got = dict(t.split("=") for t in line.split()[1:])
    agreed = ordinary_a(got, mode_declared=opt in ("charge", "mode-recovery") or command.startswith("mode="))
    require(agreed == (name == "ordinary-a"), name+" filter")
    return name, line, agreed


def main():
    require(Path("/.dockerenv").is_file() and Path.cwd().name == "stage26"
            and Path("/tmp") in Path.cwd().parents, "isolated directory")
    for path, pin in [
        ("lab-init", "75f927dc619bea22ef1baf7d40e82d80fd5645eaac5d1e82dcdca97adde466c6"),
        ("diskless.py", "8953db37a4bd5b4290de7faefc992a11405c3f228645a763a2af3805c641d0c5")]:
        require(not Path(path).is_symlink() and sha256(Path(path).read_bytes()).hexdigest()==pin, path)
    import diskless
    kernel, base = diskless.check_kernel(), diskless.inputs()
    dest = Path("runs")
    dest.mkdir()
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = [pool.submit(trial, (case, slot), base, kernel, dest) for case in CASES for slot in "ab"]
        results = [f.result() for f in futures]
    for name, line, ok in results:
        print("PASS", name, line, "ordinary_A="+str(int(ok)))
    require(len(results)==32 and sum(v[2] for v in results)==1, "matrix")


if __name__ == "__main__":
    main()
