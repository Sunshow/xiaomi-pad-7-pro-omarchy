# SPDX-License-Identifier: MIT
"""Audit the saved device observations and *separate* synthetic transactions."""
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from layout import LABELS, labels

CASES = ("query", "sealed", "target_b", "historical", "already_b", "wide_ro", "wide", "wide_alias")


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def read(path):
    require(path.is_file() and not path.is_symlink() and path.stat().st_size <= 65536, "local capture")
    return path.read_text(encoding="utf-8")


def check_vm(text):
    """Require both error reports and their independently observed effects."""
    require("Machine model: linux,dummy-virt" in text and "reboot: Power down" in text, "guest")
    require(all(s not in text for s in ("LAB failed", "Kernel panic", "READER error")), "guest failure")
    keep = ("BEGIN ", "BINDER ", "TRIAL ", "IO ", "ENTRY ", "TABLE ", "DISK ", "END ",
            "gpt_utils_set_xbl_boot_partition:", "get_scsi_node_from_bootdevice ", "block dev write failed:")
    actual = [line for line in text.splitlines() if line.startswith(keep)]
    expected = []
    names = labels()
    for case in CASES:
        active = int(case == "already_b")
        changed = case in ("target_b", "historical", "wide", "wide_alias")
        expected.extend([f"BEGIN {case}",
                         f"BINDER prop=_a slots=2 suffix=_a,_b current=0 active={active} success=1,1 merge=0"])
        if case in ("query", "already_b"):
            expected.append(f"TRIAL observe target={active}")
        else:
            prefix = "gpt_utils_set_xbl_boot_partition: "
            if case == "wide_alias":
                expected.extend([prefix + "setting /dev/block/bootdevice/by-name/xbl_b lun as boot lun",
                                 "get_scsi_node_from_bootdevice : Failed to open /sys/block/sdc/device/"
                                 "scsi_generic(No such file or directory)",
                                 prefix + "Failed to get scsi node path for xblbak"])
            elif changed:
                expected.append(prefix + "Failed to locate secondary xbl")
            else:
                expected.append("block dev write failed: Operation not permitted")
            expected.append("TRIAL ok=0 exception=-8 detail=-2 current=0 target="
                            f"{int(changed)} success=1,{int(not changed)} merge=0")
        expected.append(f"IO sectors_written={64 if changed else 0} discarded=0")
        count = 20 if changed else 0
        if changed and case.startswith("wide"):
            count = 1852
            for i, name in enumerate(names, 1):
                key, _, suffix = name.rpartition("_")
                if key in LABELS:
                    other = names.index(key + ("_b" if suffix == "a" else "_a")) + 1
                    flag = "3f" if suffix == "b" else ("73" if name == "boot_a" else "7b")
                    expected.append(f"ENTRY {i} {name} type={other} flag={flag}")
        flags = "a=73 b=3f" if changed else ("a=72 b=77" if active else "a=77 b=72")
        expected.extend([f"TABLE {i} hdr=1 crc=1 {flags}" for i in range(2)])
        expected.extend([f"DISK changed={count} outside=0 agree=1", f"END {case} misc=unchanged"])
    require(actual == expected + ["TRIAL done"], "unexpected Binder, disk, or table evidence")
    for token in ("LAB registered vendor.boot-qti VINTF", "LAB handed original binder to reader"):
        require(text.splitlines().count(token) == len(CASES), "service identity")
    return actual


def sections(text):
    result = {}
    for block in text.split("\nfile ")[1:]:
        number, _, body = block.partition("\n")
        require(number.isdigit() and number not in result, "duplicate log id")
        result[number] = body
    return result


def ordered(text, tokens):
    pos = -1
    for token in tokens:
        require(text.count(token) == 1 and text.index(token) > pos, "missing or ambiguous evidence")
        pos = text.index(token)


def device(m45, live):
    checks = m45 / "checks"
    for name, command in (("flags", "bootonce-bootloader"), ("recheck", "bootonce-bootloader"),
                          ("after", "boot-recovery"), ("reason", "boot-recovery")):
        data = read(checks / (name + ".txt"))
        require(re.findall("^command (.+)$", data, re.M) == [command], "recovery command")
    ordered(read(checks / "reason.txt"), ["BCB recovery args 58 terminated True nonzero tail False",
                                         "field recovery", "field --prompt_and_wipe_data",
                                         "field --reason=fs_mgr_mount_all"])
    returned = read(m45 / "native/live/bcb.txt")
    require(returned == read(m45 / "native/success/bcb-after.txt"), "return changed")
    ordered(returned, ["command bootonce-bootloader", "BCB recovery args 0 terminated True nonzero tail False"])
    routes = sections(read(live / "routes.txt"))
    ordered(routes["18"], ["Booting from slot (_a)", "Booting into Recovery Mode via Boot"])
    records = sections(read(live / "contract.txt"))
    for i in ("34", "82", "130"):
        words = []
        if i == "130":
            words.extend(["download bytes 67018752", "Handling Cmd: boot"])
        words.append("Booting Into Mission Mode")
        if i == "34":
            require("HASH_MISMATCH" not in records[i] and "osP_version" not in records[i], "factory log")
            words.extend(["Load Image vbmeta_a ", "Load Image vbmeta_system_a "])
        else:
            words.extend(["Load Image vbmeta_b ", "vbmeta_b: Error verifying vbmeta image: HASH_MISMATCH",
                          "osP_version prop not found"])
        words.extend(["Set RoT success", "Set Boot State success", "Authenticate complete! boot state is: orange"])
        ordered(records[i], words)


def test_rows(text):
    count = 0
    rows = text.splitlines(keepends=True)
    for i, line in enumerate(rows):
        if line.startswith(("BINDER ", "TRIAL ", "IO ", "ENTRY ", "TABLE ", "DISK ", "END ")):
            for n in (0, 2):
                try:
                    check_vm("".join(rows[:i] + [line] * n + rows[i+1:]))
                except ValueError:
                    count += 1
                else:
                    raise AssertionError("incomplete or repeated result accepted")
    return count


if __name__ == "__main__":
    m46 = Path(sys.argv[1])
    device(m46.parent / "m45", m46 / "live")
    print("Device logs: recovery request after menu, empty recovery arguments after round trip.")
    print("Factory A, B and downloaded B all reported KeyMaster setup. Download identity unproven.")
    result = None
    for path in sys.argv[2:]:
        trace = read(m46 / "test" / path)
        rows = check_vm(trace)
        if result is None:
            print("Rejected", test_rows(trace), "missing or repeated VM events")
            result = rows
        require(result == rows, "guest runs disagree")
        print(path, "8 cases: two observations, two blocked writes, four partial changes. No hardware UFS.")
    require(result is not None, "give at least one saved QEMU run")
