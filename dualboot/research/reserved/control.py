# SPDX-License-Identifier: MIT
"""QEMU-only counterfactual. Keep the original block out of the copied tree."""
from hashlib import sha256
from pathlib import Path
import shutil
import subprocess
import sys
import zlib

from fixtures import BASE, N, START, TARGET, check
from virtual import link, once, pin, replace_region


def build():
    check(Path("/.dockerenv").is_file() and Path.cwd().name == "guard31" and
          Path("/tmp") in Path.cwd().parents, "isolated VM only")
    src = Path("menu/reset/dual")
    wd = Path("menu/control/dual")
    code = pin(src/"synthetic.c", "3203076c95ac053f7585e5d0cf8451074155aa8973e70cbbcb64e21ba3e65ad8").decode()
    script = pin(src/"run.py", "1af1c66c43cbd5580f154d0ddb001d12c33ad59da9c737da7bc3f25e74e80615").decode()
    target = pin(src/"virt.dtb", BASE)
    for delta in (0, N):
        target = once(target, (START+delta).to_bytes(8, "big"), (TARGET+delta).to_bytes(8, "big"))
    shutil.copytree(src, wd, ignore=shutil.ignore_patterns("result", "synthetic.obj", "synthetic.efi"))
    code = once(code, "extern int protect_pair(", "extern int retarget_pair(")
    code = once(code, "!protect_pair(", "!retarget_pair(")
    code = once(code, "handoff, 10532, &crc)) || crc != 466286871U",
                f"handoff, {len(target)}, &crc)) || crc != {zlib.crc32(target)}U")
    old, new = "guard inserted in separate DT", "control with no guard node"
    (wd/"synthetic.c").write_text(once(code, old, new))
    link(wd)
    digest = sha256((wd/"synthetic.efi").read_bytes()).hexdigest()
    print("EFI control", digest)
    script = once(script, old, new)
    script = once(script, "2986751783a975673e8846d11651ec8fd493841d442404bd4e05e3ba058d1a37", digest)
    script = replace_region(script, "            from fixtures import verify", "            whole = ",
                            f'''            require(dt == 0xb68b0000 and
                    hashlib.sha256(snapshot(alt,len(ref))).hexdigest() == "{sha256(target).hexdigest()}",
                    "control target pair")
''')
    script = replace_region(script, '            require(snapshot(0xb6000000,len(whole)) == whole, "32 MiB after',
                            "            ranges = re.findall", '''            region = snapshot(0xb6000000,len(whole))
            print("Control bytes unchanged at PID 1:", region == whole, "tree", snapshot(dt,len(ref)) == ref,
                  "ramdisk", snapshot(src,n) == original)
            command("cont")
            require(b"original@b6000000" not in data, "unexpected reservation")
            overlaps = []
''')
    script = once(script, "                for start,end in [(0xb6000000,0xb8000000), (dst,",
                  '''                begin, last = max(first, 0xb6000000), min(limit, 0xb8000000)
                if begin < last:
                    overlaps.append((num, begin, last))
                    print("Control intersection", num.decode(), hex(begin), hex(last), last-begin,
                          "B tree", begin < dt+len(ref) and last > dt,
                          "B ramdisk", begin < src+n and last > src)
                for start,end in [(dst,''')
    script = replace_region(script, '            print("PASS 12 allocations', "        finally:",
                            '''            print("OBSERVED control B overlaps", len(overlaps),
                  "bytes", sum(end-start for _,start,end in overlaps))
            print("PASS control measured 12 allocations and A init, other payloads clear")
''')
    script = once(script, "OBSERVED native-protect", "OBSERVED control")
    (wd/"run.py").write_text(script)
    return wd


if __name__ == "__main__":
    subprocess.run([sys.executable, "-Bu", "run.py", "android", "result"],
                   cwd=build(), check=True, timeout=120)
