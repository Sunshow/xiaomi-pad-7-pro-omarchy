# SPDX-License-Identifier: MIT
"""Change only the build and trace labels after applying overlay_m11."""
from pathlib import Path
import hashlib

pins = {
    "init/main.c": "6837f5b8ce6dc56dc35253294f237abd5a972b2ffc3e5102e93bf1f88baf5ce9",
    "init/Makefile": "003ad1fedd26c8de1408a794c72e6e051084644f0d6921f8176979f36294eaa0",
    "drivers/firmware/efi/earlycon.c": "dd7d2bc5d38b6ae617ea6a8e824a0e876fa700ffeb064fc61d4a33b1e512ac1e",
    "/input/pivot.cpio.xz": "26a45c87eff033539d19f6bc76cfefa1fff1b7d5ed38f9efabdf0aa8c163500c",
    "arch/arm64/boot/Image": "773b7b03c24bddf7d2d036bee23b0326567bf456218aa9c449e45ce7203c981e",
}
if Path(__file__).resolve().parent != Path("/input") or not Path("/.dockerenv").exists():
    raise SystemExit("isolated copy required")
for name, digest in pins.items():
    if hashlib.sha256(Path(name).read_bytes()).hexdigest() != digest:
        raise SystemExit(f"unexpected input: {name}")
for name in ("init/main.c", "init/Makefile", "drivers/firmware/efi/earlycon.c"):
    path = Path(name)
    path.write_text(path.read_text().replace("M11", "M12"))
