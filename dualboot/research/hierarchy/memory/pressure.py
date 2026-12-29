# SPDX-License-Identifier: MIT
"""Diskless reference experiments. All addresses below are virtual machine RAM."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json
import re
from geometry import check, run, prepare, LENGTH, A, B

CASES = {
    "baseline": {}, "default-file": {"files": ("qcom", "default")},
    "neither": {"files": ()}, "b-control": {"slot": "b", "protected": False},
    "pressure-open": {"ceiling": 0xba200000, "protected": False},
    "pressure-original": {"ceiling": 0xba200000},
    "pressure-covered": {"ceiling": 0xba200000, "shadows": True},
    "pressure-b": {"slot": "b", "protected": False, "ceiling": 0xba200000, "shadows": True},
    "upper-gap": {"ceiling": 0xd8000000, "shadows": True},
}
WINDOWS = {"kernel": (0xb2000000, 0xb42d0000), "original": (0xb6000000, 0xb8000000),
           "copy": (A, A+LENGTH), "tree": (0xba000000, 0xba200000)}


def test(out, name):
    params = CASES[name]
    slot = params.get("slot", "a")
    fstab = {"default-file": "D", "neither": "-"}.get(name, "Q")
    data = run(out/(name+".log"), **params).decode(errors="replace")
    expected = (f"MUYU-STAGE force=0 initRecovery=0 fsRecovery=0 mode=0 modules=modules.load fstab={fstab} "
                f"cfg={slot} early={slot} later={slot} current={slot} active=b sources=1")
    for text in ("Load bootconfig: 865 bytes", "Run /init as init process", expected,
                 f"MUYU-LAB cfgA={int(slot=='a')} cfgB={int(slot=='b')} cmdA=0 cmdB=0 normal=0 vendor=1"):
        check(data.count(text) == 1, (name, text))
    for text in ("Kernel panic", "unpacking failed", "Assertion", "OVERLAP DETECTED", "WARNING: CPU"):
        check(text not in data, (name, text))
    ranges = {}
    geometry = json.loads(Path("geometry.json").read_text())
    for start, last, index in re.findall(
            r"OF: reserved mem: (0x[0-9a-f]+)\.\.(0x[0-9a-f]+) .*? test(\d\d)\n", data):
        i, start, end = int(index), int(start, 16), int(last, 16)+1
        size, align, base, span = geometry[i][:4]
        check(i not in ranges and end-start == size and base <= start < end <= base+span and
              start % align == 0, (name, i, "bad range"))
        check(all(start >= y or x >= end for x, y in ranges.values()), (name, "overlap"))
        ranges[i] = start, end
    check(len(ranges) == 12, (name, len(ranges)))
    def touches(lo, hi):
        return any(lo < y and hi > x for x, y in ranges.values())
    active = B if slot == "b" else A
    check(not touches(active, active + LENGTH), (name, "active initrd"))
    hits = [key for key, bounds in WINDOWS.items() if touches(*bounds)]
    if params.get("protected", True):
        check("original" not in hits and "original@b6000000" in data, name)
    if params.get("shadows"):
        check(not set(hits) & {"tree", "kernel"}, name)
    print("PASS", name, "slot", slot, "fstab", fstab, "allocations", len(ranges),
          "hits", ",".join(hits) or "-", flush=True)
    return hits


if __name__ == "__main__":
    prepare()
    out = Path("pressure")
    out.mkdir()
    with ThreadPoolExecutor(max_workers=2) as pool:
        tasks = {name: pool.submit(test, out, name) for name in CASES}
        result = {name: t.result() for name, t in tasks.items()}
    check("original" in result["pressure-open"], "missing unprotected control")
    check(not result["pressure-covered"], "incomplete protection")
    print("PASS 9 diskless boots, 108 allocations, live initrd excluded throughout")
