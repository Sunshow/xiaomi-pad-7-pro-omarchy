# SPDX-License-Identifier: MIT
"""Supply only the two known stock archives and public prefix to the lab."""
import hashlib
from pathlib import Path
import sys
p=Path("inputs/slot_b")
b=(p/"vendor_boot_b.img").read_bytes()
g=(p/"init_boot_b.img").read_bytes()
if (hashlib.sha256(b).hexdigest()!="bf06c9aa55fd4a6be78600e1f05c7885e798a9b4b88e128f0b65f374a82b08d0"
    or hashlib.sha256(g).hexdigest()!="36013d30ee63f765d06903e29beadb8d3c440fed6d649bdc4c84f529c39731a4"
    or sys.stdout.isatty()):
    raise ValueError("backup or output")
off=sum((v+4095)//4096*4096 for v in (2128,20026575,1885033,108))
sys.stdout.buffer.write(b[4096:4096+20026575]+g[4096:4096+2307770]+b[off:off+205])
