# SPDX-License-Identifier: MIT
"""Read known stock components as data. Only boot the simulated #M23 Linux."""
from hashlib import sha256
from pathlib import Path

old = Path("mixed.py").read_bytes()
if sha256(old).hexdigest() != "925761b3ce38676effdce692743e6528ebecf919b3229dac35f47c615cf72c76":
    raise ValueError("unexpected mixed test")
s = old.decode()
for before, after in [
    ("handoff_m22.py", "handoff_m23.py"),
    ('"v-stock"', '"v-gap"'),
    ('"_b"\\nandroidboot.force_normal_boot=1\\n', '"_b"\\n'),
    ("ljust(3239", "ljust(2096"),
    ("vendor + generic + text", "vendor + generic + bytes(1143) + text"),
    ("parts = 127 if", "parts = 31 if"),
    ("normal=1 exact=1", "normal=0 exact=0"),
    ('".img", ".efi"', '".img", ".efi", ".toml", ".z"'),
    ('"synthetic-tree":', '"synthetic-tree" or path.name == "Image":'),
    ("for before, after in [", """for before, after in [
    ("expected_check | parts << 16", "expected_check | parts << 16 | (1143 | 2096 << 15 | 3 << 30) << 32"),
    ("gap=0 cfg=0 zero=0 page=0", "gap=1143 cfg=2096 zero=1 page=1"),"""),
]:
    if s.count(before) != 1:
        raise ValueError(before)
    s = s.replace(before, after)
exec(compile(s, "gap-input", "exec"))
