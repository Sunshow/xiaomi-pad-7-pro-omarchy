# SPDX-License-Identifier: MIT
"""QEMU only. Publish a DT copy pointing at a fully prepared synthetic ramdisk."""
from pathlib import Path
import shutil
import subprocess
import sys
import zlib
from refusal import PINS
from recovery import digest, once
from vectors import BASE, footer

CASES = {
    "direct": "", "size-fail": "could not size target", "read-fail": "could not read target",
    "bad-copy": "target mismatch", "bad-bounds": "mismatch in original bounds",
    "after-tree": "abort after publication",
}


def build(label):
    if not (Path("/.dockerenv").is_file() and Path.cwd().name == "dual" and
            Path("/tmp") in Path.cwd().parents and label in CASES):
        raise ValueError("isolated QEMU fixture only")
    src = Path("vm-route/protected/dual")
    for file, value in PINS.items():
        if digest(src/file) != value:
            raise ValueError(file)
    out = Path("vm-route") / label / "dual"
    out.mkdir(parents=True)
    for path in src.iterdir():
        if path.is_file() and not path.name.startswith(("synthetic.", "run.")):
            shutil.copyfile(path, out/path.name)
    # This value is only an independent check. The EFI provider still scans
    # its input and constructs the destination on demand.
    raw = (src/"initrd").read_bytes()
    if len(raw) != 473417 or raw[-885:] != footer(BASE):
        raise ValueError("fixture")
    buf = bytearray(22337604)
    buf[:115] = raw[:115]
    buf[20026575:20026575+len(raw)-1000] = raw[115:-885]
    buf[-885:] = footer(BASE.replace("slot_suffix=_b", "slot_suffix=_a"))
    s = (src/"synthetic.c").read_text()
    s = once(s, "#define VM_N 22337604U", f"#define CASE_ID {list(CASES).index(label)}\n"
             f"#define EXPECTED_CRC {zlib.crc32(buf)}U\n#define VM_N 22337604U")
    s = once(s, "    if (!dst || *size < VM_N) {", '''    if ((CASE_ID == 1 && !dst) || (CASE_ID == 2 && dst))
        return EFI_DEVICE_ERROR;
    if (!dst || *size < VM_N) {''')
    start = s.index("static EFI_STATUS launch(EFI_SYSTEM_TABLE")
    end = s.index("EFI_STATUS EFIAPI Lab(", start)
    s = s[:start] + Path("direct.inc").read_text().rstrip("\n") + "\n\n" + s[end:]
    if "InstallMultipleProtocolInterfaces" in s or s.count("bs->StartImage(") != 1:
        raise ValueError("unexpected EFI publication")
    (out/"synthetic.c").write_text(s)
    inc = "/project/Mu_Basecore/MdePkg/Include"
    subprocess.run(["clang", "--target=aarch64-windows-msvc", "-Oz", "-Wall", "-Wextra", "-Werror",
                    "-ffreestanding", "-fno-builtin", "-fshort-wchar", "-I"+inc, "-I"+inc+"/AArch64",
                    "-c", "synthetic.c", "-o", "synthetic.obj"], check=True, cwd=out)
    objects = ["detach", "retarget", "fdt", "fdt_check", "fdt_ro", "fdt_wip", "runtime", "extra"]
    subprocess.run(["lld-link", "/machine:arm64", "/subsystem:efi_application", "/entry:Lab", "/opt:ref",
                    "/timestamp:0", "/nodefaultlib", "/out:synthetic.efi", "synthetic.obj",
                    *[str(Path("dt-lib", name+".o").resolve()) for name in objects]], check=True, cwd=out)
    script = once((src/"run.py").read_text(), PINS["synthetic.efi"], digest(out/"synthetic.efi"))
    a = script.index('            wait("vm: only DT copy detached")')
    if label == "direct":
        b = script.index('            wait("EFI stub: Using DTB', a)
        script = script[:a] + '''            wait("vm: separate A input, B fixture preserved")
            wait("vm: target verified, only two address values in DT copy replaced")
            wait("vm: start GKI")
''' + script[b:]
        script = once(script, '            current, = re.findall(', '''            require(b"EFI stub: Loaded initrd" not in data and
                    b"EFI stub: ERROR: Failed to load initrd" not in data, "extra source")
            current, = re.findall(''')
        script = once(script, '            key("ret", "start 0")\n            linux()',
                      '''            start = time.monotonic()
            wait("muyu: start 0", 24)
            require(time.monotonic() - start > 13, "timer")
            linux()''')
        script = script.replace("PASS protected", "PASS direct").replace("OBSERVED protected", "OBSERVED direct")
    else:
        b = script.index("        finally:", a)
        script = script[:a] + '''            wait("vm: FAILURE")
            wait("vm: restored prior tree and released target")
            wait("vm: scratch released")
            wait("muyu: StartImage:")
            wait("muyu: picker 3200x2136 timeout 0")
            frame("failed")
            trace_at = 0
            key("ret", "start 0")
            linux()
            data = serial.read_bytes()
            require(b"vm: start GKI" not in data and b"MUYU-STAGE" not in data and
                    b"Kernel panic" not in data and data.count(b"muyu: picker ") == 2, "unexpected takeover")
            print("PASS LABEL refused before GKI -> menu -> #M23 /init")
'''.replace("FAILURE", CASES[label]).replace("LABEL", label) + script[b:]
    (out/"run.py").write_text(script)
    return out


if __name__ == "__main__":
    label, = sys.argv[1:]
    subprocess.run([sys.executable, "-Bu", "run.py", "android", "result"],
                   cwd=build(label), check=True, timeout=140)
