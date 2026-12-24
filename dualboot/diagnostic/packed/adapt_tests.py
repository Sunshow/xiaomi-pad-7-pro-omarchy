# SPDX-License-Identifier: MIT
"""Reuse #M22's entry checks and post-EFI observations with the compressed image."""
from hashlib import sha256
from pathlib import Path


def read(name, pin):
    data = Path(name).read_bytes()
    if sha256(data).hexdigest() != pin:
        raise ValueError(name)
    return data.decode()


def once(before, after):
    global s
    if s.count(before) != 1:
        raise ValueError(before)
    s = s.replace(before, after)


s = read("entry_m22.py", "67e321d461e01e44493fc08ab727fe37fc8c3e66a841b46576589f6a6484bbdc")
once("from pack_m22 ", "from pack_m23 ")
once("ram04-m22.img", "ram04-m23.img")
once('"ram04-m21.img", "Image"', '"ram04-m22.img", "board23.fat"')
if Path("entry_m23.py").exists():
    if Path("entry_m23.py").read_text() != s:
        raise ValueError("entry mismatch")
else:
    Path("entry_m23.py").write_text(s)

s = read("handoff_m22.py", "ba29fdbf09d5d4e274115ad01aed906bbe17b141fad9b790d4aa8a41f24c9184")
s = s.replace("M22", "M23")
once("ram04-m22.img", "ram04-m23.img")
once("from pack_m22 import EMPTY, REPORT, DTB, FAT, IMAGE, KSIZE, OFFSET, SIZE, TRIAL, checked",
     "from pack_m23 import EMPTY, FAT, OFFSET, SIZE, TRIAL, checked, disk_for\nfrom compress import kernel")
once("    for msg in expected:", '''    expected.append("M23 gap=0 cfg=0 zero=0 page=0")
    for msg in expected:''')
begin = s.index("    image = checked(fat[OFFSET")
end = s.index('    (wd / "data.fat").write_bytes(fat)', begin)
s = s[:begin] + '''    require(mode in ("flip-dt", "flip-rd", "el1", "el2", "a710",
                     "control", "original", "bad-packed", "bad-report"), "mode")
    level = "el1" if mode in ("el1", "original") else "el2"
    record = EMPTY
    image = kernel("board" if mode == "original" else level)
    if mode != "original":
        fat = disk_for(level, wd)
        record = checked(Path("report21.bin").read_bytes(), len(EMPTY),
                         "e156b6c9066b49892a038c44712378f70ae7f3ea6c19ec0805aad00c925bd712")
        pos = fat.index(EMPTY)
        fat = bytearray(fat.replace(EMPTY, record))
        if mode == "bad-report":
            fat[pos+184] ^= 1
        if mode == "bad-packed":
            fat[fat.index(Path("linux-" + level + ".z").read_bytes())+40000000] ^= 1
''' + s[end:]
once("            observe(vm, wd, image, out, mode, reserved, record)", '''            if mode.startswith("bad-"):
                deadline = time.monotonic()+42
                log = wd / "serial"
                while vm.poll() is None and time.monotonic() < deadline:
                    if log.exists() and b"UNIXNU: muyu: StartImage:" in log.read_bytes():
                        break
                    time.sleep(.1)
                events = log.read_bytes()
                code = b"(1B)" if mode == "bad-packed" else b"(21)"
                errors = [v for v in events.splitlines() if b"UNIXNU: muyu: StartImage:" in v]
                require(len(errors)==1 and code in errors[0].upper() and b"Read:" in errors[0], str(errors))
                print("PASS return to menu", errors[0].decode())
            else:
                observe(vm, wd, image, out, mode, reserved, record)''')
with Path("handoff_m23.py").open("x") as f:
    f.write(s)
