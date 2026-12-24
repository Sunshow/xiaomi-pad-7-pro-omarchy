# SPDX-License-Identifier: MIT
"""QEMU only. Negative control. An actual GKI may take over even after an initrd read error."""
from pathlib import Path
import shutil
import subprocess
import sys
from priority import PINS
from recovery import digest, once

PINS = {**PINS,
    "synthetic.c": "14af9b9e99419b863eabe38bcf2de795d642afc7977d7e4503a991906efed0eb",
    "run.py": "0097b691fda1f72ef30eefeeaf8f80ddbffd8d12eef26a56a9cfa9ad1a25a847",
    "synthetic.efi": "ad58a5fe1988b89ca461ec8e136cb3fabfb10c932fe18dc75d01a0c12b3ba145",
    "virt.dtb": "7e9aed8bcfd2194d1e437d316a2eb484521870b284247b56ac7c6a47e02ab862",
}


def build(case):
    if not (Path("/.dockerenv").is_file() and Path.cwd().name == "dual" and
            Path("/tmp") in Path.cwd().parents and case in ("query", "read")):
        raise ValueError("QEMU only")
    src = Path("vm-route/protected/dual")
    for file, value in PINS.items():
        if digest(src/file) != value:
            raise ValueError(file)
    out = Path("vm-route") / case / "dual"
    out.mkdir(parents=True)
    for path in src.iterdir():
        if path.is_file() and not path.name.startswith(("synthetic.", "run.")):
            shutil.copyfile(path, out/path.name)
    code = (src/"synthetic.c").read_text()
    before = '    if (!dst || *size < VM_N) {'
    code = once(code, before, r'''    if (FAULT_CONDITION) {
        note("vm: fixture I/O refused\r\n");
        return EFI_DEVICE_ERROR;
    }
'''.replace("FAULT_CONDITION", "!dst" if case == "query" else "dst") + before)
    (out/"synthetic.c").write_text(code)
    inc = "/project/Mu_Basecore/MdePkg/Include"
    subprocess.run(["clang", "--target=aarch64-windows-msvc", "-Oz", "-Wall", "-Wextra", "-Werror",
                    "-ffreestanding", "-fno-builtin", "-fshort-wchar", "-I"+inc, "-I"+inc+"/AArch64",
                    "-c", "synthetic.c", "-o", "synthetic.obj"], check=True, cwd=out)
    objects = ["detach", "fdt", "fdt_check", "fdt_ro", "fdt_wip", "runtime", "extra"]
    subprocess.run(["lld-link", "/machine:arm64", "/subsystem:efi_application", "/entry:Lab", "/opt:ref",
                    "/timestamp:0", "/nodefaultlib", "/out:synthetic.efi", "synthetic.obj",
                    *[str(Path("dt-lib", name+".o").resolve()) for name in objects]], check=True, cwd=out)
    script = once((src/"run.py").read_text(), PINS["synthetic.efi"], digest(out/"synthetic.efi"))
    start = script.index('            if True:\n                wait("vm: separate A input')
    end = script.index("        finally:", start)
    script = script[:start] + '''            wait("vm: fixture I/O refused")
            wait("EFI stub: ERROR: Failed to load initrd")
            wait("EFI stub: Exiting boot services")
            wait("Kernel panic - not syncing: VFS: Unable to mount root fs", 18)
            data = serial.read_bytes()
            require(data.count(b"vm: start GKI") == data.count(b"vm: fixture I/O refused") == 1 and
                    b"MUYU-STAGE" not in data and b"vm: restored prior" not in data and
                    b"Load bootconfig:" not in data, "unexpected recovery or alternate ramdisk")
            print("OBSERVED LABEL -> EFI exit -> no root, forced QMP reset follows")
            trace_at = (wd/"trace").stat().st_size
            command("system_reset")
            wait("muyu: picker 3200x2136 timeout 15", 35)
            frame("again")
            key("ret", "start 0")
            linux()
            print("PASS negative control LABEL -> VFS panic -> QMP reset -> #M23 /init")
'''.replace("LABEL", case) + script[end:]
    # After external reset the earlier panic stays in the serial transcript.
    script = once(script, '            if b"Kernel panic" in buf:', '            if b"Kernel panic" in buf[pos:]:')
    (out/"run.py").write_text(script)
    return out


if __name__ == "__main__":
    label, = sys.argv[1:]
    subprocess.run([sys.executable, "-Bu", "run.py", "android", "result"],
                   cwd=build(label), check=True, timeout=125)
