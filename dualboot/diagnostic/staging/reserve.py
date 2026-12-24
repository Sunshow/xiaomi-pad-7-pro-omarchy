# SPDX-License-Identifier: MIT
"""Carve a 32 MiB reservation out of RAM / 04 in a fresh isolated build."""
from hashlib import sha256
from pathlib import Path
import re

src = Path("/project/Platforms/Xiaomi/muyuPkg/Library/MemoryMapLib/MemoryMapLib.c")
if not Path("/.dockerenv").exists() or Path.cwd() != Path("/test"):
    raise SystemExit("disposable builder required")
for path, expected in [
    (src, "915772fb8ab764bfad603e5788e36e61081449e6ae1ae16b45a9f2dd2e500288"),
    (Path("ram04.fd"), "da58bef55a5d1aedcd7b16c6b390afd90384ab5fdd146b2d2f6c582470c0f38b"),
    (Path("UniXNU.efi"), "b5e061df1396015b137c2691321366634d8cc84ca629bb899496082c505b5408"),
]:
    if sha256(path.read_bytes()).hexdigest() != expected:
        raise SystemExit(f"unexpected RAM / 04 input {path}")
old = src.read_text()
heap = '  {"DXE_Heap",            0xB1000000, 0x17000000, AddMem, SYS_MEM, SYS_MEM_CAP, Conv,   WRITE_BACK_XN},'
hole = '  {"MuyuStage",           0xC6000000, 0x02000000, AddMem, SYS_MEM, SYS_MEM_CAP, Reserv, WRITE_BACK_XN},'
if old.count(heap) != 1:
    raise SystemExit("unexpected heap")
new = old.replace(heap, heap.replace("17000000", "15000000") + "\n" + hole)
regions = sorted((int(a, 16), int(b, 16), name) for name, a, b in
                 re.findall(r'\{"([^"]+)",\s*(0x[0-9A-F]+), (0x[0-9A-F]+)', new))
ram = [item for item in regions if item[0] >= 0x80000000]
if len(regions) != 40 or any(base + n > nxt for (base, n, _), (nxt, _, _) in zip(ram, ram[1:])):
    raise SystemExit("incorrect region count or overlapping RAM")
src.write_text(new)
print("board map", sha256(src.read_bytes()).hexdigest())
