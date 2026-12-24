# SPDX-License-Identifier: MIT
"""Reuse the #M20 reader. Classify candidate cells and checksum a bounded pair."""
from pathlib import Path
from hashlib import sha256
import runpy

for name, pin in [
    ("layout.c", "c4996ca097ffe16a14383dadc42facbc5166bb99af4d70b47d2a8fecdd1dcd3c"),
    ("link20.sh", "82b272ed68fd5affb2e917e6afa662a59c0598928d3df91ac5684ab51d3c1418"),
    ("shim_m20.py", "2a610369e64b1802f703722896ff1f42a2cf250468fc6398d7988452fcc5a30e"),
    ("measure.h", "ec6519c0c365c24da2fb6b48de78a31c330ca6a1656093a956e32e06dccb08b0"),
]:
    if sha256(Path(name).read_bytes()).hexdigest() != pin:
        raise ValueError(name)
runpy.run_path("shim_m20.py")
s = Path("Entry20.S").read_text()
if s.count("0x303259554d55594d") != 1:
    raise ValueError("marker")
Path("Entry21.S").write_text(s.replace("#M20", "#M21").replace("0x303259554d55594d", "0x313259554d55594d"))
s = Path("layout.c").read_text()
s = s.replace("void probe(", "static void collect(").replace("0x4d3230", "0x4d3200")
# 16-bit counters, saturating instead of carrying into the next category.
s = s.replace("static bool hints(", r'''static void hit(u64 *c, unsigned shift, bool match) {
    if (match && ((*c >> shift) & 0xffff) != 0xffff) *c += 1ULL << shift;
}

static unsigned category(const char *key, bool chosen) {
    if (chosen) return 32;
    if (equal(key, "reg") || equal(key, "ranges") || equal(key, "dma-ranges") ||
        equal(key, "alloc-ranges") || equal(key, "linux,usable-memory-range")) return 48;
    if (((strlen(key) >= 12 && !memcmp(key, "mi,mdss-dsi-", 12)) ||
         (strlen(key) >= 14 && !memcmp(key, "qcom,mdss-dsi-", 14))) &&
        strlen(key) >= 8 && equal(key+strlen(key)-8, "-command")) return 16;
    return 0;
}

static bool hints(''')
s = s.replace("            for (int i = 0; i+4 <= n; i+=4) {",
              "            unsigned shift = category(key, off == chosen);\n"
              "            for (int i = 0; i+4 <= n; i+=4) {")
for i in [9, 10, 11]:
    line = next(v for v in s.splitlines() if f"a[{i}] +=" in v)
    s = s.replace(line, f"                hit(&a[{i}], shift, " + line.split(" += ")[1][:-1] + ");")
s += r'''
#include "measure.h"

void probe(u64 f, u64 image, u64 size, u64 *a) {
    collect(f, image, size, a);
    if (!muyu_valid_pair(a)) {
        a[6] |= 256;
        return;
    }
    a[14] = muyu_crc(a[1], a[2]) | ((u64)muyu_crc(a[3], a[4]) << 32);
    a[15] = 0x4d3231;
}
'''
Path("probe21.c").write_text(s)
Path("link21.sh").write_text(Path("link20.sh").read_text().replace(
    "python3 -IB shim_m20.py\n", "").replace("layout.c", "probe21.c").replace(
    "layout.o", "probe21.o").replace("layout.elf", "probe21.elf").replace("Entry20", "Entry21"))
