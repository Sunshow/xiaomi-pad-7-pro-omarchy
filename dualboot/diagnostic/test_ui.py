"""Run only in the offline RAM / 05 test directory after packing."""
# SPDX-License-Identifier: MIT
from pathlib import Path
import subprocess
from pack import require

record = Path("diag.bin")
pending = b"MUYU05__PENDING!"
require(record.read_bytes() == pending, "expected an empty record")
try:
    record.write_bytes(b"MUYU05__YY--BB\x00\x15")
    for case in ("timer", "linux", "missing", "keys"):
        subprocess.run(["python3", "-u", "qemu.py", case], check=True)
        log = Path("qemu-" + case + ".log").read_text(errors="replace")
        require("FDT Y   RD Y 21M   MAP 00 | DT -   CMD -   CFG B   ALL B" in log, "report")
finally:
    record.write_bytes(pending)
