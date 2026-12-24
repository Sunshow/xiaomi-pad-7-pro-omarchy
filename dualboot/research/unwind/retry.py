# SPDX-License-Identifier: MIT
"""Try the same child twice without a firmware reset, then use Omarchy."""
from pathlib import Path
import subprocess
import sys
from recovery import once, digest

out = Path("vm-unwind/abort/dual")
if (not Path("/.dockerenv").is_file() or Path("/tmp") not in Path.cwd().parents or
        Path.cwd().name!="dual" or digest(out/"run.py") !=
        "a879c3e399e665f6c03445da38673bedebfb0943ff7c03ade094b787846927c0" or
        digest(out/"synthetic.efi")!="84d4a33054e2aa59b3e5f6284ab287e846ce97c8b77c74321bfe1cf7fae1381a"):
    raise ValueError("rebuild the pinned abort fixture in isolated QEMU")
code = (out/"run.py").read_text()
code = once(code, "            trace_at = 0\n", '''            key("down","selected 4")
            key("ret","confirm 4")
            key("ret","start 4")
            wait("vm: restored prior tree, protocols and child detached")
            wait("muyu: StartImage: Aborted")
            wait("muyu: picker 3200x2136 timeout 0")
            frame("again")
            require((out/"failed.png").read_bytes()==(out/"again.png").read_bytes(), "different failure")
            time.sleep(15.5)
            require(b"muyu: start 0" not in serial.read_bytes(), "rearmed countdown")
            trace_at = 0
''')
code = once(code, '                require(messages.count(k.encode())==v, k)',
            '''                if k == "muyu: picker ": v = 3
                elif k != "muyu: start 0": v *= 2
                require(messages.count(k.encode())==v,k)
            require(messages.count(b"vm: restored prior tree")==2 and
                    messages.count(b"config: 5 entries")==1,"unexpected reboot")''')
code = once(code, "PASS recovery abort", "PASS twice without a reset")
with (out/"repeat.py").open("x") as fp:
    fp.write(code)
subprocess.run([sys.executable, "-Bu", "repeat.py", "android", "twice"],
               check=True, cwd=out, timeout=130)
