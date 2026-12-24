# SPDX-License-Identifier: MIT
"""Read known stock components as data. Only boot the simulated #M25 Linux."""
from hashlib import sha256
from pathlib import Path

old = Path("mixed.py").read_bytes()
if sha256(old).hexdigest() != "925761b3ce38676effdce692743e6528ebecf919b3229dac35f47c615cf72c76":
    raise ValueError("unexpected mixed test")
s = old.decode()
for before, after in [
    ("handoff_m22.py", "handoff_m25.py"),
    ('"v-stock"', '"v-gap"'),
    ('"_b"\\nandroidboot.force_normal_boot=1\\n', '"_b"\\n'),
    ("ljust(3239", "ljust(865"),
    ("vendor + generic + text", "vendor + generic + bytes(2374) + text"),
    ("parts = 127 if", "parts = 31 if"),
    ("normal=1 exact=1", "normal=0 exact=0"),
    ('".img", ".efi"', '".img", ".efi", ".toml", ".z"'),
    ('"synthetic-tree":', '"synthetic-tree" or path.name == "Image":'),
    ("for before, after in [", """for before, after in [
    ("(1, 1, 0) if valid", "(1, 1, 0x401) if valid"),
    ("expected_check | parts << 16", "expected_check | parts << 16 | (2374 | 865 << 15 | 1 << 30) << 32"),
    ("gap=0 cfg=0 zero=0 page=0", "gap=2374 cfg=865 zero=1 page=0"),"""),
]:
    if s.count(before) != 1:
        raise ValueError(before)
    s = s.replace(before, after)
exec(compile(s, "gap-input", "exec"))
