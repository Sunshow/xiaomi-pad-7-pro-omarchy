# SPDX-License-Identifier: MIT
"""Only in QEMU. Hold each possible non-empty subset of three destinations."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory


def pin(name, digest):
    data = Path(name).read_bytes()
    if sha256(data).hexdigest() != digest:
        raise ValueError(name)
    return data.decode()


def one(text, key, update):
    if text.count(key) != 1:
        raise ValueError(key)
    return text.replace(key, update)


def run(mask):
    source = pin("reserved_panel.c", "cdaa5829949c21a552cbdca217cf0f5667cb4c4092c63eacd4bbf106cfb4e0f7")
    pin("virtual_panel.c", "79f10991416bb24b8b5dd7d17343cb81acc9a11795fd1f973b871fb4a9f6a349")
    harness = pin("handoff_m32.py", "f5bc84874b9fb576a238e797895e2aa608f6206bafda41d624d76da1ca6ca888")
    folder = Path.cwd()/("blocked-"+str(mask))
    folder.mkdir()
    source = one(source,"0xc6000000ULL","0xb6000000ULL")
    # Keep Linux payload and EFI launcher unchanged. Only the emulated panel
    # owns these pages. Read the sentinels before Linux frees init pages.
    owner = 7 ^ mask
    state = 63 | owner << 6 | owner << 16 | owner << 19 | 1 << 22
    kinds = 0x0080008000010080
    full = 15
    before = ""
    compare = ""
    for i, (bit, loc) in enumerate([(0,0xb2000000), (2,0xb8000000), (3,0xba000000)]):
        if mask & 1 << i:
            state |= 14 << (32+8*i)
            full &= ~(1 << bit)
            kinds |= 4 << (bit*16)
            before += f"""    addr = {loc + 4096:#x}ULL;
    rc = s->AllocatePages(AllocateAddress, EfiLoaderData, 1, &addr);
    if (rc != EFI_SUCCESS || addr != {loc+4096:#x}ULL) return EFI_UNSUPPORTED;
    s->SetMem((VOID *)addr, 4096, {201+i});
"""
            compare += f'            require(snapshot({loc+4096},4096,True) == bytes([{201+i}])*4096, "sentinel {i}")\n'
    end = "    return OriginalPanel(parent, st);"
    source = one(source, end, before+end)
    with TemporaryDirectory() as d:
        wd = Path(d)
        for file in Path.cwd().iterdir():
            if file.is_file() and file.name not in ("reserved.efi","reserved_panel.c"):
                (wd/file.name).symlink_to(file)
        (wd/"reserved_panel.c").write_text(source)
        inc="/project/Mu_Basecore/MdePkg/Include"
        subprocess.run(["clang", "--target=aarch64-windows-msvc", "-Oz", "-Wall", "-Wextra", "-Werror",
                        "-ffreestanding", "-fno-builtin", "-fshort-wchar", "-I"+inc, "-I"+inc+"/AArch64",
                        "-c", "reserved_panel.c", "-o", "reserved.obj"], cwd=wd, check=True)
        subprocess.run(["lld-link", "/machine:arm64", "/subsystem:efi_application", "/entry:Panel",
                        "/timestamp:0", "/nodefaultlib", "/out:reserved.efi", "reserved.obj"], cwd=wd, check=True)
        panel = (wd/"reserved.efi").read_bytes()
        for old,new in [
            ("680960,", str(len(panel))+","),
            ("7a35d7c099e69ddfe54c32280bfcc29c5217ed25f1a2c024178c9cd5b90bab6f",sha256(panel).hexdigest()),
            ("}.get(mode, 0x7fffff)", "}.get(mode, "+hex(state)+")"),
            ("desc >> 16 == 0xff",f"desc >> 16 == {15+(full<<4)}"),
            ("0x0080008000010080 if reserved",f"{kinds} if reserved"),
            ("            valid = reserved", compare+'            print("sentinels intact")\n            valid = reserved'),
        ]:
            harness = one(harness,old,new)
        (wd/"case.py").write_text(harness)
        with (folder/"run.log").open("xb") as log:
            trial = subprocess.run([sys.executable,"-Bu","case.py","el2",folder/"out"],
                                   cwd=wd,stdout=log,stderr=subprocess.STDOUT,timeout=100)
    log = (folder/"run.log").read_text()
    print("mask",mask,trial.returncode,[v for v in log.splitlines() if
          v.startswith(("probe ","sentinels","ValueError","PASS "))],flush=True)
    return trial.returncode == 0 and "PASS menu" in log and "sentinels intact" in log


if __name__ == "__main__":
    if not (Path("/.dockerenv").exists() and Path.cwd().name=="lab" and Path("/tmp") in Path.cwd().parents):
        raise ValueError("QEMU lab required")
    with ThreadPoolExecutor(max_workers=4) as pool:
        results=list(pool.map(run,range(1,8)))
    if not all(results):
        raise ValueError("check VM cases")
