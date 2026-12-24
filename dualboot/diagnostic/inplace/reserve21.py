# SPDX-License-Identifier: MIT
"""Change only the heap geometry on a disposable, verified #M20 build."""
from hashlib import sha256
from pathlib import Path
import re

p = Path("/project/Platforms/Xiaomi/muyuPkg/Library/MemoryMapLib/MemoryMapLib.c")
if not Path("/.dockerenv").exists() or Path.cwd() != Path("/test"):
    raise SystemExit("isolated builder only")
for source, pin in [
    (p, "c61a3c9f8ba22b1cc2cfdc9f8f788769938d56f0130be65da11dfbc789eb85fe"),
    (Path("SILICIUM_UEFI.fd"), "0d0bb866868658e0ed78c24661a4c34993287ab9c80ee6e5c6be3d981e93961a"),
    (Path("UniXNU.efi"), "b5e061df1396015b137c2691321366634d8cc84ca629bb899496082c505b5408"),
]:
    if sha256(source.read_bytes()).hexdigest() != pin:
        raise ValueError(source)
s = p.read_text()
old = """  {"DXE_Heap",            0xB1000000, 0x15000000, AddMem, SYS_MEM, SYS_MEM_CAP, Conv,   WRITE_BACK_XN},
  {"MuyuStage",           0xC6000000, 0x02000000, AddMem, SYS_MEM, SYS_MEM_CAP, Reserv, WRITE_BACK_XN},"""
new = """  {"MuyuLow",             0xB1000000, 0x05000000, AddMem, SYS_MEM, SYS_MEM_CAP, Conv,   WRITE_BACK_XN},
  {"MuyuOriginal",        0xB6000000, 0x02000000, AddMem, SYS_MEM, SYS_MEM_CAP, Reserv, WRITE_BACK_XN},
  {"DXE_Heap",            0xB8000000, 0x10000000, AddMem, SYS_MEM, SYS_MEM_CAP, Conv,   WRITE_BACK_XN},"""
if s.count(old) != 1:
    raise ValueError("unexpected layout")
s = s.replace(old, new)
regions = sorted((int(a, 16), int(b, 16), name) for name, a, b in
                 re.findall(r'\{"([^"]+)",\s*(0x[0-9A-F]+), (0x[0-9A-F]+)', s))
ram = [r for r in regions if r[0] >= 0x80000000]
if len(regions) != 41 or any(lo + n > nxt for (lo, n, _), (nxt, _, _) in zip(ram, ram[1:])):
    raise ValueError("bad regions")
p.write_text(s)
print("map", sha256(p.read_bytes()).hexdigest())
