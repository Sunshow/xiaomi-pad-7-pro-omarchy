# SPDX-License-Identifier: MIT
"""Test that the synthetic EFI initrd is consumed with a separate FDT copy."""
from pathlib import Path
import shutil
import subprocess
import sys
from priority import PINS
from recovery import digest, once

SOURCES = {
    "stale": ("8a5d32362448ab899c53ee6931de6c6adfd969a257c31b17f0ec0463f48dce5e",
              "ead6497b3b8de1a413830b70f826601152f158440075b451272117603361705c",
              "d772a119f639d2dadf6509dce82fd17b09ed90abdeb907e94e505e38e6ed6e3a"),
    "reserved": ("5965161f1d4c57920c97ad7770fcecf9e8bfc0ad0aac5053a9b5b1ff81ab656e",
                 "ba06e1314bbfb6a157d2ae1cad2eb037147b8ace25ab02afcd30c19b9d1d41bd",
                 "4e9e76b039ddf0da783461ddec67afaf765a4fb0ba78f97a54e2d0070a4aabc0"),
}
LABELS = {"clean": "stale", "protected": "reserved", "wrong": "reserved"}


def run(label):
    if not (Path("/.dockerenv").is_file() and Path.cwd().name == "dual" and
            Path("/tmp") in Path.cwd().parents):
        raise ValueError("QEMU lab only")
    base = LABELS[label]
    src = Path("vm-route")/base/"dual"
    pins = dict(PINS)
    pins["synthetic.c"], pins["synthetic.efi"], pins["run.py"] = SOURCES[base]
    pins["virt.dtb"] = "7e9aed8bcfd2194d1e437d316a2eb484521870b284247b56ac7c6a47e02ab862"
    for name, want in pins.items():
        if digest(src/name) != want:
            raise ValueError(name)
    out = Path("vm-route")/label/"dual"
    out.mkdir(parents=True)
    for path in src.iterdir():
        if path.is_file() and not path.name.startswith(("synthetic.", "run.")):
            shutil.copyfile(path, out/path.name)
    s = (src/"synthetic.c").read_text()
    s = once(s, "static UINT8 *original;", """static UINT8 *original;
static _Alignas(8) UINT8 handoff[sizeof(virtual_tree)];
extern int detach_pair(const void *, void *, unsigned, unsigned, unsigned long long, unsigned);""")
    s = once(s, "rc = bs->InstallConfigurationTable(&fdt, lab_tree);", r"""if (!detach_pair(lab_tree, handoff, sizeof(handoff), sizeof(handoff),
                     (UINTN)original, EXPECTED_LEN) || !fixture_matches()) {
        note("vm: original pair mismatch\r\n");
        rc = EFI_COMPROMISED_DATA;
        goto cleanup;
    }
    note("vm: only DT copy detached\r\n");
    rc = bs->InstallConfigurationTable(&fdt, handoff);""".replace(
        "EXPECTED_LEN", "VM_N - 1" if label == "wrong" else "VM_N"))
    s = once(s, "    bs->SetMem(original, VM_N, 0);\n    if (EFI_ERROR(bs->FreePages",
             "    bs->SetMem(handoff, sizeof(handoff), 0);\n"
             "    bs->SetMem(original, VM_N, 0);\n    if (EFI_ERROR(bs->FreePages")
    (out/"synthetic.c").write_text(s)
    inc = "/project/Mu_Basecore/MdePkg/Include"
    subprocess.run(["clang", "--target=aarch64-windows-msvc", "-Oz", "-Wall", "-Wextra", "-Werror",
                    "-ffreestanding", "-fno-builtin", "-fshort-wchar", "-I"+inc, "-I"+inc+"/AArch64",
                    "-c", "synthetic.c", "-o", "synthetic.obj"], check=True, cwd=out)
    objects = ["detach", "fdt", "fdt_check", "fdt_ro", "fdt_wip", "runtime", "extra"]
    subprocess.run(["lld-link", "/machine:arm64", "/subsystem:efi_application", "/entry:Lab", "/opt:ref",
                    "/timestamp:0", "/nodefaultlib", "/out:synthetic.efi", "synthetic.obj",
                    *[str(Path("dt-lib", name+".o").resolve()) for name in objects]], check=True, cwd=out)
    app = digest(out/"synthetic.efi")
    print(label, "EFI", app)
    program = once((src/"run.py").read_text(), pins["synthetic.efi"], app)
    if label == "wrong":
        a = program.index('            wait("vm: start GKI")')
        b = program.index('        finally:', a)
        program = program[:a]+'''            wait("vm: original pair mismatch")
            wait("vm: restored prior tree, protocols and child detached")
            wait("vm: scratch released")
            wait("muyu: StartImage: Compromised Data")
            wait("muyu: picker 3200x2136 timeout 0")
            frame("failed")
            trace_at = 0
            key("ret", "start 0")
            linux()
            require(b"vm: start GKI" not in serial.read_bytes(), "started on error")
            print("PASS wrong -> menu -> #M23 /init")
''' + program[b:]
    else:
        program = once(program, '            wait("vm: start GKI")',
                       '            wait("vm: only DT copy detached")\n            wait("vm: start GKI")')
        program = once(program, '            suffix = current.decode()', '''            suffix = current.decode()
            require(suffix == "a", "stale B used despite EFI copy")''')
        program = once(program, "PASS "+base, "PASS "+label)
        program = once(program, "OBSERVED "+base, "OBSERVED "+label)
    (out/"run.py").write_text(program)
    subprocess.run([sys.executable, "-Bu", "run.py", "android", "result"],
                   cwd=out, check=True, timeout=140)


if __name__ == "__main__":
    case, = sys.argv[1:]
    run(case)
