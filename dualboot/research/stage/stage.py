# SPDX-License-Identifier: MIT
"""Diskless QEMU first-stage reference tests. All files and flags are artificial."""
from hashlib import sha256
from pathlib import Path
import re
import struct
import subprocess
from tempfile import TemporaryDirectory

PINS = {
    "property_service.cpp": "db04cf9add647bafb9f08b468b2e33c603a67e07644330b318204c7dd5bd07d2",
    "init.c": "a979dae12b40beeafa8f27d6790f03cf42ee818e98afaeddfebd505aa58056b5",
    "diskless.py": "8953db37a4bd5b4290de7faefc992a11405c3f228645a763a2af3805c641d0c5",
    "check_slot_consumers.py": "3b9346d250e0e54ff11bfc0df81ee5d95142345dab706e4cc98f171e5c45b691",
    "consumer.cc": "eb39212d6d44f420f56640369886a0e805a33b9f9aef65d50f6e75b379c87e62",
    "boot_config.cpp": "5576a474d7f7061902445d91c263aa599a29af6841e526315d857b7e22d31ef3",
    "first_stage_init.cpp": "fc3715048505b96e82c0868985b158f773dbe46973cbc35b7a21d9a3c7b98b57",
    "fstab.cpp": "6c1583d2afef848de11ec0626878b32f746415cacade575fca2023d65a893d89",
    "util.cpp": "8813bf71ad3c917be9e10f8c98654255b79d39935fe310c595afb6ba970c2c95",
}


def build():
    if not (Path("/.dockerenv").exists() and Path.cwd().name == "stage26" and
            Path("/tmp") in Path.cwd().parents):
        raise ValueError("isolation")
    for k, digest in PINS.items():
        if Path(k).is_symlink() or sha256(Path(k).read_bytes()).hexdigest() != digest:
            raise ValueError(k)
    from check_slot_consumers import build as slots, excerpt, function
    init, boot, stage, fs, util = (Path(name).read_text() for name in
                                  ("init.c", "boot_config.cpp", "first_stage_init.cpp",
                                   "fstab.cpp", "util.cpp"))
    source = slots().split("void verify(")[0]
    source = source.replace("static std::string config;", "")
    source = source.replace(function(source, "void fs_mgr_get_boot_config("),
                            "bool fs_mgr_get_boot_config(const std::string&, std::string*);\n")
    includes = Path("consumer.cc").read_text().split("// AOSP_BOOTCONFIG_READER")[0]
    source += "".join(excerpt(s, "/*", "*/") + "*/\n" for s in (boot, stage, fs, util))
    predicates = (function(util, "bool IsRecoveryMode()") + function(fs, "bool InRecovery()") +
                  function(fs, "std::string GetFstabPath()") +
                  excerpt(stage, "enum class BootMode", "void FreeRamdisk(") +
                  function(stage, "bool ForceNormalBoot(") +
                  function(stage, "std::string GetModuleLoadList(") +
                  function(stage, "static bool IsChargerMode(") +
                  function(stage, "static BootMode GetBootMode("))
    props = Path("property_service.cpp").read_text()
    order = "    ProcessKernelDt();\n    ProcessKernelCmdline();\n    ProcessBootconfig();"
    template = Path("main.cc").read_text()
    if order not in props or order not in template:
        raise ValueError("property import order")
    imports = (excerpt(props, "/*", "*/") + "*/\n" +
               excerpt(props, "static void ProcessKernelDt()", "void PropertyInit()"))

    for marker, text in [
        ("// READERS", excerpt(boot, "void ImportBootconfigFromString(", "}  // namespace fs_mgr")),
        ("// RESOLVER", function(boot, "bool fs_mgr_get_boot_config(")),
        ("// FIRST_STAGE", predicates),
        ("// PROPERTY_READERS", imports),
    ]:
        if template.count(marker) != 1:
            raise ValueError(marker)
        template = template.replace(marker, text)
    source += init.replace("int main(void)", includes + template + "\nint main(void)").replace(
        'dprintf(1, "MUYU-LAB cfgA=', 'stage();\n\t\tdprintf(1, "MUYU-LAB cfgA=')
    Path("guest.cc").write_text(source)
    subprocess.run(["g++", "-std=c++17", "-Os", "-Wall", "-Wextra", "-Werror", "-static", "-s",
                    "guest.cc", "-o", "lab-init"], check=True)


# name: module mode, file returned by GetFstabPath, source -> early -> late -> HAL
EXPECTED = {
    "profile": (0, "Q", "bbbb"),
    "system-recovery": (1, "R", "bbbb"),
    "sbin-only": (0, "R", "bbbb"),
    "charger": (2, "Q", "bbbb"),
    "missing-fstab": (0, "-", "bbbb"),
    "a": (0, "Q", "aaaa"),
    "a-dt": (0, "Q", "abbb"),
    "a-property": (0, "Q", "aabb"),
    "a-cmd": (0, "Q", "aabb"),
    "a-agree": (0, "Q", "aaaa"),
    "b-cmd": (0, "Q", "bbaa"),
    "a-both": (0, "Q", "abbb"),
}


def test(name, kernel, out):
    import diskless
    mode, path, slots = EXPECTED[name]
    # File markers model access(F_OK) and stat only. No module or recovery program.
    rows = [(d, 0o40755, b"", 0, 0) for d in
            ["lib", "lib/modules", "first_stage_ramdisk", "system", "system/bin", "sbin"]]
    files = ["lib/modules/modules.load", "lib/modules/modules.load.recovery"]
    if name != "missing-fstab":
        files.append("first_stage_ramdisk/fstab.qcom")
    marker = {"system-recovery": "system/bin/recovery", "sbin-only": "sbin/recovery",
              "a-dt": "lab-dt", "a-both": "lab-dt", "a-property": "lab-property"}.get(name)
    if marker:
        files.append(marker)
    rows += [(f, 0o100400, b"", 0, 0) for f in files]
    if marker == "lab-dt":
        rows += [("fixture", 0o40755, b"", 0, 0), ("fixture/slot_suffix", 0o100400, b"_b\0", 0, 0)]
    synthetic = diskless.inputs() + diskless.archive(rows)
    cfg = (f"androidboot.hardware=qcom\nandroidboot.slot_suffix=_{slots[0]}\n"
           "androidboot.force_normal_boot='0'\nandroidboot.boot_devices=lab-bus\n"
           "androidboot.bootdevice=lab-one\n")
    if name == "charger":
        cfg += "androidboot.mode=charger\n"
    body = cfg.encode().ljust(865, b"\n")
    rd = synthetic.ljust(22336719, b"\0") + body
    rd += struct.pack("<II", len(body), sum(body)) + b"#BOOTCONFIG\n"
    prefix = "console=ttyAMA0 earlycon=pl011,0x09000000 loglevel=7 "
    extra = "init=/init bootconfig "
    cmdslot = {"a-cmd":"b", "a-agree":"a", "b-cmd":"a", "a-both":"a"}.get(name)
    if cmdslot:
        extra += f"androidboot.slot_suffix=_{cmdslot} "
    sources = 1 + int(cmdslot is not None) + int(marker in ("lab-dt", "lab-property"))
    extra = (extra+"lab.pad=").ljust(1436-len(prefix), "z")
    with TemporaryDirectory() as temp:
        log = diskless.run(Path(temp), kernel, rd, cpu="cortex-a710", el=2, extra=extra)
    (out/(name+".log")).write_bytes(log)
    modules = "modules.load.recovery" if mode == 1 else "modules.load"
    want = (f"MUYU-STAGE force=0 initRecovery={int(name == 'system-recovery')} "
            f"fsRecovery={int(path == 'R')} mode={mode} modules={modules} fstab={path} "
            f"cfg={slots[0]} early={slots[1]} later={slots[2]} current={slots[3]} active=b sources={sources}")
    lab = (f"MUYU-LAB cfgA={int(slots[0]=='a')} cfgB={int(slots[0]=='b')} "
           f"cmdA={int(cmdslot=='a')} cmdB={int(cmdslot=='b')} normal=0 vendor=1")
    got = [s for s in log.decode(errors="replace").splitlines() if s.startswith("MUYU-")]
    if got != [want, lab] or re.search(b"Kernel panic|unpacking failed|Assertion", log):
        raise ValueError((name, got))
    print("PASS", name, want)


if __name__ == "__main__":
    build()
    import diskless
    kernel = diskless.check_kernel()
    out = Path("cases")
    out.mkdir()
    for label in EXPECTED:
        test(label, kernel, out)
