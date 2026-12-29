# SPDX-License-Identifier: MIT
"""QEMU only. Put input archives in RAM before firmware entry, outside both FATs."""
from hashlib import sha256
from pathlib import Path
import shutil
import subprocess
import sys

from vendor32 import read, require, REFUSED

SAMPLE = Path("menu/ordinary/dual")
INITRD = "8d046f9c15220671790de185b1d0b96cc88046c4efc64473d4e3bd5412aaa588"


def prepare(case):
    from virtual import link, once, replace_region
    require(case in ("prefilled", "wrong-source", "missing-source"), "case")
    code = read(SAMPLE/"synthetic.c", "7627c378709bae4c3234b50e2c9b36bd865ee2c886325fa0b25630ba13debdc3").decode()
    script = read(SAMPLE/"run.py", "217011cde789ac26624ce9292a900c0bb3cb3be6d2dade10d414e2d5e3317631").decode()
    read(SAMPLE/"record.h", "edc0b0b8940ac1c98c6dd2c86550585261a48838e38590fefed9e70eab4dcd49")
    source = read(SAMPLE/"initrd", INITRD)
    tree = read(SAMPLE/"virt.dtb", "496329e75edbe398caa6e3026a5a1bb16274fb579dd7998bb5b5c9657a217f70")
    wd = Path("menu")/case/"dual"
    shutil.copytree(SAMPLE, wd, ignore=shutil.ignore_patterns("result", "synthetic.obj", "synthetic.efi"))
    # Neither the preloaded DT nor the vendor archive is supplied by the EFI
    # program. Only a reference record and a reference DT remain in its data.
    (wd/"expected").write_bytes(source[-885:])
    code = once(code, r'.incbin \"initrd\"', r'.incbin \"expected\"')
    code = once(code, "(UINTN)lab_rd, 22337604", "(UINTN)lab_rd, MC_TOTAL")
    code = once(code, "lab_rd + (22337604 - MC_TOTAL)", "lab_rd")
    code = once(code, "used != 22337604", "used != MC_TOTAL")
    code = replace_region(code, "    bs->SetMem((VOID *)addr, 0x2000000, 0);", "    EFI_STATUS rc = EFI_COMPROMISED_DATA;",
                          "    /* Read the 32 MiB reserved by this virtual machine. */\n")
    # Only release the range, do not overwrite the input when returning to Linux.
    code = once(code, "    bs->SetMem((VOID *)addr, 0x2000000, 0);", "")
    script = once(script, '("data", 96 << 20, files)', '("data", DISK_SIZE, files)')
    script = once(script, '    files = {', '    require(DISK_SIZE == 63766528, "RAM disk size")\n    files = {')
    if case != "missing-source":
        if case == "wrong-source":
            damaged = bytearray(source)
            damaged[0] ^= 1
            (wd/"initrd").write_bytes(damaged)
        script = once(script, '    for disk in ("boot", "data"):', '''    for name, addr in (("virt.dtb", 0xb68b0000), ("initrd", 0xb6ab1000)):
        args += ["-device", f"loader,file={Path(name).resolve()},addr={addr:#x},force-raw=on"]
    for disk in ("boot", "data"):''')
    if case != "prefilled":
        code = replace_region(code, "    rc = bs->ExitBootServices(", "static EFI_STATUS launch",
                              "    (void)self;\n    return EFI_ABORTED;\n}\n\n")
        require("bs->ExitBootServices(" not in code, "unexpected exit")
        script = replace_region(script, '            wait("vm: B fixture verified")', "        finally:", REFUSED)
    (wd/"synthetic.c").write_text(code)
    link(wd)
    app = (wd/"synthetic.efi").read_bytes()
    require(tree in app and source[:4096] not in app and len(app) < 131072, "external input")
    digest = sha256(app).hexdigest()
    script = once(script, "64322f3365da71a03b69027e715ac2981de3eb60e8cf8d60fa5eeabc743380fb", digest)
    (wd/"run.py").write_text(script)
    print("QEMU", case, len(app), digest)
    return wd


if __name__ == "__main__":
    require(Path("/.dockerenv").is_file() and Path("/tmp") in Path.cwd().parents
            and Path.cwd().name == "vendor32", "disposable QEMU lab only")
    read("virtual.py", "19e3ef8a30db455cb9af3d1e11d0f314efa611990ca76fabb1f0fd398dfec5e0")
    for name in sys.argv[1:] or ("prefilled", "missing-source", "wrong-source"):
        subprocess.run([sys.executable, "-Bu", "run.py", "android", "result"],
                       cwd=prepare(name), check=True, timeout=155)
