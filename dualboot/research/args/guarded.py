# SPDX-License-Identifier: MIT
"""Exercise the guarded Android choice in QEMU. No board firmware."""
from hashlib import sha256
from pathlib import Path
from prepare import PINS, check
from modes import once, digest
import shutil
import subprocess
import struct
import sys

F = Path("mode-emptyplain/dual")
prefix = "mode-emptyplain/dual/"
check(PINS)
check({prefix+"run.py": "2a3ab766672aca90674a9975777bd6dfbcff8f1db5fe9432552c4d52386cc4b8",
       prefix+"prepare.py": "51908d84b8e9ce70d2da05137476873fc60ddbe7e9e4fca748d5404e161bca88",
       prefix+"synthetic.c": "255403932cdc0134057e233d17dc95382fdaf1c2f2c04ea247db25d7474c051a",
       prefix+"initrd": "dd066b74dfbaf90406bf3625401d02300c8e4ad622c6e94654e497b3f873218d",
       "virtual_panel.efi": "a7624c4612cfa57fbb1ba151dc7486d188dc9c280068b58e58c4fc8621701f09",
       "mode-emptyplain/dual/virt.dtb": "5e1856029944de3a34b8cd6159058584377950109c46d86510320486859c2283",
       "mode-emptycharge/dual/virt.dtb": "45797be1394851348369e7017bbdfae21e7da19b2abddc91d077e0e5bb54270d",
       "mode-emptyclash/dual/virt.dtb": "c8b759d74f38751c6336e4639c0f047d1cdbdaed4126843a9cc904f5c880733a"})

case, = sys.argv[1:]
trees = {"plain": "plain", "clash": "clash", "charger": "charge", "duplicate": "plain"}
tree = Path("mode-empty"+trees[case])/"dual/virt.dtb"
out = Path("guard-"+case)/"dual"
out.mkdir(parents=True)
for file in list(PINS) + ["virtual_panel.efi", "prepare.py"]:
    if not Path(file).is_absolute():
        shutil.copyfile(F/file, out/file)

# Keep both views of the chosen tree identical, including negative cases.
data = tree.read_bytes()
for name in ("virt.dtb", "virt-el2.dtb"):
    (out/name).write_bytes(data)
cfg = (F/"initrd").read_bytes()
if case == "duplicate":
    # Two identical entries and a valid checksum are still ambiguous.
    body = (cfg[-885:-20].rstrip(b"\n") + b'\nandroidboot.slot_suffix = "_a"\n').ljust(865, b"\n")
    cfg = cfg[:-885] + body + struct.pack("<II", len(body), sum(body)) + b"#BOOTCONFIG\n"
(out/"initrd").write_bytes(cfg)
src = (F/"synthetic.c").read_text()
src = once(src, r'.incbin \"virt.dtb\"\n.text', r'.incbin \"virt.dtb\"\nlab_tree_end:\n.text')
src = once(src, "EFI_STATUS EFIAPI Lab(", """extern UINT8 lab_tree_end[];
extern int lab_inputs(const VOID *, UINTN, const UINT8 *, UINTN);
EFI_STATUS EFIAPI Lab(""")
src = once(src, '    note("vm: begin GKI', r'''    if (!lab_inputs(lab_tree, (UINTN)lab_tree_end-(UINTN)lab_tree,
                    lab_rd, (UINTN)lab_end-(UINTN)lab_rd)) {
        note("vm: lab inputs refused\r\n");
        return EFI_COMPROMISED_DATA;
    }
    note("vm: begin GKI''')
(out/"synthetic.c").write_text(src)
inc = "/project/Mu_Basecore/MdePkg/Include"
subprocess.run(["clang", "--target=aarch64-windows-msvc", "-Oz", "-Wall", "-Wextra", "-Werror",
                "-ffreestanding", "-fno-builtin", "-fshort-wchar", "-I"+inc, "-I"+inc+"/AArch64",
                "-c", "synthetic.c", "-o", "synthetic.obj"], cwd=out, check=True)
obj = [str((Path("gate-obj")/(f+".obj")).resolve()) for f in
       ("gate", "runtime", "fdt", "fdt_check", "fdt_ro")]
subprocess.run(["lld-link", "/machine:arm64", "/subsystem:efi_application", "/entry:Lab", "/opt:ref",
                "/timestamp:0", "/nodefaultlib", "/out:synthetic.efi", "synthetic.obj", *obj],
               cwd=out, check=True)

old = digest(F/"virt-el2.dtb")
builder = once((out/"prepare.py").read_text(), old, sha256(data).hexdigest())
(out/"prepare.py").write_text(builder)
run = once((F/"run.py").read_text(),
           "1906510bd0bd8d7c8660bef2dca43c3c7e23f6035721a684e2616e5ff7d7204d",
           digest(out/"synthetic.efi"))
if case != "plain":
    start = run.index('            if case == "android":\n                for text in [')
    end = run.index("        finally:", start)
    run = run[:start] + '''            wait("vm: lab inputs refused")
            wait("muyu: StartImage: Compromised Data")
            wait("muyu: picker 3200x2136 timeout 0")
            frame("failed")
            key("ret", "start 0")
            linux()
            log = serial.read_bytes()
            require(b"vm: begin GKI" not in log and b"vm: start GKI" not in log and
                    b"Kernel panic" not in log and log.count(b"muyu: start 0") == 1 and
                    log.count(b"muyu: start 4") == 1, "GKI should be refused")
            print("PASS refused before GKI load, manual Omarchy reached /init")
''' + run[end:]
(out/"run.py").write_text(run)
subprocess.run([sys.executable, "-Bu", "run.py", "android", "result"], cwd=out, check=True, timeout=85)
if case == "plain":
    from modes import verify
    verify("emptyplain", (out/"result/serial.log").read_text())
