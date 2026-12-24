# SPDX-License-Identifier: MIT
"""Only for the QEMU virt menu. Test which description of RAM reaches the GKI."""
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys

from qmp import PINS
from recovery import digest, once

AUDIT = {**PINS,
    "synthetic.c": "6b3a4cefd793958c1950c9d48a51ddb7d65fbfcc6ee34e4be7567ff5a81fcf07",
    "synthetic.efi": "6eb6cdc6e83e76fb95fb596d8e9bb06841bb200ee0630e9d497b90affb235ccb",
    "run.py": "cad96a7e8b8dee2a5c022668d5a978257d79082ba93c01f2bdc4898a622ceb37",
    "virt.dtb": "7e9aed8bcfd2194d1e437d316a2eb484521870b284247b56ac7c6a47e02ab862",
    "initrd": "90ade54ba454856613d6186794edfcba6cb786db82a9c840e4e52bedece6b827",
    "/usr/bin/qemu-system-aarch64": "819ec1020c52a5a951f22d3c9ef5bdddef7c0dd61c589dc0fc8edb2ba311bbb2",
}
LABELS = ("dt-gap", "dt-noefi", "efi-reserve")
# The interval is wholly inside the 3 GiB QEMU guest. Claim pages before
# changing the DT as well, so this test can never move the child into the gap.
RESERVE = r'''    EFI_PHYSICAL_ADDRESS gap = 0x50000000ULL;
    if (EFI_ERROR(bs->AllocatePages(AllocateAddress, CLAIM_TYPE, 0x40000, &gap)))
        return EFI_OUT_OF_RESOURCES;
    note("vm-map: claimed 1 GiB at 0x50000000 as CLAIM_TYPE\r\n");
    rc = launch(st, child);
    if (EFI_ERROR(bs->FreePages(gap, 0x40000))) unsafe_return();
    return rc;'''


def compile_lab(out):
    inc = "/project/Mu_Basecore/MdePkg/Include"
    subprocess.run(["clang", "--target=aarch64-windows-msvc", "-Oz", "-Wall", "-Wextra", "-Werror",
                    "-ffreestanding", "-fno-builtin", "-fshort-wchar", "-I"+inc, "-I"+inc+"/AArch64",
                    "-c", "synthetic.c", "-o", "synthetic.obj"], check=True, cwd=out)
    objects = ["detach", "retarget", "fdt", "fdt_check", "fdt_ro", "fdt_wip", "runtime", "extra"]
    subprocess.run(["lld-link", "/machine:arm64", "/subsystem:efi_application", "/entry:Lab", "/opt:ref",
                    "/timestamp:0", "/nodefaultlib", "/out:synthetic.efi", "synthetic.obj",
                    *[str(Path("dt-lib", name+".o").resolve()) for name in objects]], check=True, cwd=out)


def inputs(label):
    if not (Path("/.dockerenv").is_file() and Path.cwd().name == "dual" and
            Path("/tmp") in Path.cwd().parents and re.fullmatch("[a-z0-9-]+", label)):
        raise ValueError("isolated lab required")
    src = Path("vm-route/audit8/dual")
    for key, pin in AUDIT.items():
        if digest(src/key) != pin:
            raise ValueError(key)
    out = Path("vm-memory")/label/"dual"
    out.mkdir(parents=True)
    for p in src.iterdir():
        if p.is_file() and not p.name.startswith(("synthetic.", "run.")):
            shutil.copyfile(p, out/p.name)
    return out, (src/"synthetic.c").read_text(), (src/"run.py").read_text()


def update(code, dt, gap, noefi):
    if gap:
        # Preserve start and top of RAM. The omitted middle GiB has no devices.
        subprocess.run(["/usr/bin/fdtput", "-t", "x", dt, "/memory@40000000", "reg",
                        "0", "40000000", "0", "10000000", "0", "90000000", "0", "70000000"], check=True)
        if dt.read_bytes().count(struct.pack(">4Q", 0x40000000, 1 << 28, 0x90000000, 7 << 28)) != 1:
            raise ValueError("gap")
    if noefi:
        b = dt.read_bytes()
        if b.count(b"lab.pad=zzzzzz") != 1:
            raise ValueError("bootargs")
        dt.write_bytes(b.replace(b"lab.pad=zzzzzz", b"noefi lab.pad="))
    code, hits = re.subn(r"static const UINT8 virtual_tree\[\] = \{[0-9,]+\};",
                         "static const UINT8 virtual_tree[] = {" + ",".join(map(str, dt.read_bytes())) + "};", code)
    if hits != 1:
        raise ValueError("tree reference")
    return code


def build(label):
    if label not in LABELS:
        raise ValueError(label)
    out, code, script = inputs(label)
    gap = label != "efi-reserve"
    kind = "EfiLoaderData" if gap else "EfiReservedMemoryType"
    code = update(code, out/"virt.dtb", gap, label == "dt-noefi")
    code = once(code, "    return launch(st, child);", RESERVE.replace("CLAIM_TYPE", kind))
    (out/"synthetic.c").write_text(code)
    compile_lab(out)
    script = once(script, AUDIT["synthetic.efi"], digest(out/"synthetic.efi"))
    script = once(script, '            print("OBSERVED direct", suffix)', r'''            require(b"vm-map: claimed 1 GiB at 0x50000000 as KIND" in data, "claim")
            memory, = re.findall(rb"Memory: (\d+)K/(\d+)K available", data)
            print("OBSERVED LABEL", suffix, "available, total KiB", *map(int, memory))'''.replace(
        "LABEL", label).replace("KIND", kind))
    (out/"run.py").write_text(once(script, "PASS audit8", "PASS "+label))
    return out


if __name__ == "__main__":
    label, = sys.argv[1:]
    subprocess.run([sys.executable, "-Bu", "run.py", "android", "result"],
                   cwd=build(label), check=True, timeout=145)
