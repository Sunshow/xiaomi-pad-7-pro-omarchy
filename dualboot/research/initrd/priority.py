# SPDX-License-Identifier: MIT
"""QEMU virt only. Compare a prior DT ramdisk with a competing EFI input."""
from pathlib import Path
import re
import shutil
import subprocess
import sys
from recovery import TAGS, once, digest

PINS = {**TAGS,
    "synthetic.c": "58867e492b6c637a7f91827ed58efa210d3b1be593bc07aa6c6ca0650f3863e6",
    "synthetic.efi": "294adc0d1dd089957c1f8b12360ca82d8e0dba516d460723f762e171c59c348f",
    "run.py": "fb4df7ae6a66b1925defe0c13c128a94b183553984b3e080ce116bb9e3ea7c48",
    "record.h": "e00fc78fabee862184a51151c16b04818dd2dc8dbaa6aeb1efcb45d63976613a",
    "/usr/bin/fdtput": "bd712844d309ce60557a024ce5781a5e83c7291e7fc9e34df94740a32295637f",
}
CASES = ("stale", "reserved", "dt-only", "efi-only")


def build(case):
    if not (Path("/.dockerenv").is_file() and Path.cwd().name == "dual" and
            Path("/tmp") in Path.cwd().parents and case in CASES):
        raise ValueError("isolated QEMU case required")
    src = Path("vm-copy/base/dual")
    for f, want in PINS.items():
        if digest(src/f) != want:
            raise ValueError(f)
    out = Path("vm-route") / case / "dual"
    out.mkdir(parents=True)
    for p in src.iterdir():
        if p.is_file() and not p.name.startswith(("synthetic.", "run.py")):
            shutil.copyfile(p, out/p.name)
    # The only synthetic address pair is inside QEMU virt's 3 GiB RAM.
    # Use this pair only after a successful claim by EDK II.
    dt = out/"virt.dtb"
    if case != "efi-only":
        for key, addr in [("start", "b6ab1000"), ("end", "b7ffe844")]:
            subprocess.run(["/usr/bin/fdtput", "-t", "x", dt, "/chosen",
                            "linux,initrd-"+key, "0", addr], check=True)
    tree = dt.read_bytes()
    print("synthetic DT", len(tree), digest(dt))
    s = (src/"synthetic.c").read_text()
    s, hits = re.subn(r"static const UINT8 virtual_tree\[\] = \{[0-9,]+\};",
                      "static const UINT8 virtual_tree[] = {" + ",".join(map(str, tree)) + "};", s)
    if hits != 1:
        raise ValueError("tree reference")
    s = once(s, '''    if (used != 473417 || EFI_ERROR(bs->AllocatePool(EfiLoaderData, VM_N, (VOID **)&original)))
        return EFI_OUT_OF_RESOURCES;''', r'''    EFI_PHYSICAL_ADDRESS addr = 0xb6ab1000;
    if (used != 473417 || EFI_ERROR(bs->AllocatePages(AllocateAddress, MEMORY_TYPE,
            EFI_SIZE_TO_PAGES(VM_N), &addr)) || addr != 0xb6ab1000)
        return EFI_OUT_OF_RESOURCES;
    original = (UINT8 *)(UINTN)addr;
    note("vm: old B ramdisk pages reserved\r\n");'''.replace(
        "MEMORY_TYPE", "EfiReservedMemoryType" if case == "reserved" else "EfiLoaderData"))
    s = once(s, "bs->FreePool(original)", "bs->FreePages(addr, EFI_SIZE_TO_PAGES(VM_N))")
    if case == "dt-only":
        s = once(s, "    rc = bs->InstallMultipleProtocolInterfaces(&dev,",
                 "    if (FALSE) {\n    rc = bs->InstallMultipleProtocolInterfaces(&dev,")
        s = once(s, "    if (FAULT == 3)", "    }\n    if (FAULT == 3)")
    (out/"synthetic.c").write_text(s)
    subprocess.run([sys.executable, "-B", "-c", "from prepare import check,PINS,compile_app;"
                    "check(PINS);compile_app('synthetic','Lab')"], cwd=out, check=True)
    program = once((src/"run.py").read_text(), PINS["synthetic.efi"], digest(out/"synthetic.efi"))
    a = program.index('            wait("vm: B fixture verified")')
    b = program.index("        finally:", a)
    block = '''            wait("vm: old B ramdisk pages reserved")
            wait("vm: B fixture verified")
            wait("vm: start GKI")
            if HAVE_EFI:
                wait("vm: separate A input, B fixture preserved")
                wait("EFI stub: Loaded initrd from LINUX_EFI_INITRD_MEDIA_GUID")
            wait("EFI stub: Using DTB from configuration table")
            wait("EFI stub: Exiting boot services")
            wait("Load bootconfig: 865 bytes", 16)
            wait("MUYU-LAB cfgA=", 18)
            time.sleep(.25)
            data = serial.read_bytes()
            line, = re.findall(rb"MUYU-STAGE [^\\r\\n]+", data)
            print(line.decode())
            current, = re.findall(rb"cfg=([ab]) ", line)
            suffix = current.decode()
            require(f"cfg={suffix} early={suffix} later={suffix} current={suffix} active=b sources=1".encode()
                    in line, "split readings")
            require(f"MUYU-LAB cfgA={int(suffix=='a')} cfgB={int(suffix=='b')} cmdA=0 cmdB=0".encode()
                    in data, "second check")
            require(data.count(b"vm: 22336719 prefix bytes equal") == int(HAVE_EFI), "provider count")
            print("OBSERVED CASE", suffix)
            trace_at = (wd/"trace").stat().st_size
            command("system_reset")
            wait("muyu: picker 3200x2136 timeout 15", 35)
            frame("again")
            key("ret", "start 0")
            linux()
            require(b"Kernel panic" not in serial.read_bytes(), "panic")
            print("PASS CASE", suffix, "-> menu -> #M23 /init")
'''
    program = program[:a] + block.replace("CASE", case).replace("HAVE_EFI", str(case != "dt-only")) + program[b:]
    (out/"run.py").write_text(program)
    return out


if __name__ == "__main__":
    label, = sys.argv[1:]
    subprocess.run([sys.executable, "-Bu", "run.py", "android", "result"],
                   cwd=build(label), check=True, timeout=140)
