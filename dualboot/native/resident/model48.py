# SPDX-License-Identifier: MIT
"""Reuse the isolated menu harness and assert the actual PID 1 branch."""
from pathlib import Path
from hashlib import sha256

p=Path("route45.py")
assert Path("/.dockerenv").exists() and Path.cwd().parent.name.startswith("menu48.")
assert sha256(p.read_bytes()).hexdigest()=="400005c12f8151db05ae99eb487f7a26d9ed5580d3256cd1481ee9f3867bdfa8"
s=p.read_text().replace("bundle-m45.","menu48.")
s=s.replace('from disk45 import fixed, TABLET, MACHINE, EMPTY, require','''from disk48 import fixed, EMPTY, require
TRIAL="8dacb4e613fde6772784f0825d78fb3112c7029251380a187950b422fbfa27e1"
TABLET="129ec4bedb9d0cf44e7725aa26ff488c01bca30dd888b82f5e08d8686b28ba2e"
MACHINE="d4f7dfe68a6d3c17ecc183cb5a63aa5cf76003a03cb52c37b2bd7a3ef3be0852"''')
s=s.replace("from handoff_m36 import kernel, start_pc, EFI, START",'''from verify_handoff import start_pc, EFI
from compress48 import kernel
START=0x1c82f48''')
s=s.replace("66312f563b447e2049cf03d6b2f5c78135096472da581cdf739800ec146b7d13","170a3b0e10552b40f249776b23c6cc55e79c36d1ce11cbfb62ef4186a7afc508")
s=s.replace("panel.efi","guarded48.efi").replace("entry45.report","entry48.report")
s=s[:s.index('modes={')]+'''modes={"default","select","cancel","navigation","old-route","forced","bad-option","corrupt"}
case=sys.argv[1]
require(case in modes,"test selection")
out=Path(sys.argv[2])
out.mkdir()
disk=fixed("machine48.fat",MACHINE)
if case=="corrupt":
    z=Path("linux-el2.z").read_bytes()
    require(disk.count(z)==1,"packed app")
    idx=disk.index(z)+24
    disk=disk[:idx]+bytes([disk[idx]^1])+disk[idx+1:]
'''+s[s.index('if case=="old-route":'):]
s=s.replace('b\'id = "hyperos45"\'','b\'id = "nativeA48"\'').replace('id = "storage43"','id = "hyperos45"')
s=s.replace('default="hyperos45"','default="nativeA48"')
s=s[:s.index('if case in ("bad-archive"')]+s[s.index("msg=bytearray(report)"):]
s=s.replace("0x3c15f03","0x39f5f03").replace("0x3c88128","0x3a68128")
s=s.replace('if b"Run /init as init process" in data:', '''if b" as init process" in data:
                expected=b"/muyu-a" if case=="select" else b"/init"
                choice=b"HyperOS via stock A" if case=="select" else b"Omarchy"
                require(b"Run "+expected+b" as init process" in data and b"M48 choice="+choice in data,"wrong request")
                require(b"Initramfs unpacking failed" not in data,"initramfs")''')
s=s.replace("#M36 SMP","#M48 SMP").replace("Linux M36 banner, notes, init","Linux M48 banner, notes, init")
s=s[:s.index('                    expected={"select"')]+'''                    if case=="corrupt":
                        wait("muyu: StartImage:",20)
                        wait("muyu: picker 3200x2136 timeout 0")
                        frame("refused")
                        unchanged()
                        require(snap(FB+0x1b00000,4)==bytes(4),"early exit")
                        print("PASS",case,"stayed in menu")
                        return
'''+s[s.index("            linux()"):]
s=s.replace('log.count(b"muyu: start 0")==1','log.count(b"muyu: start 0")==int(case!="select")')
s=s.replace('Path("/tmp")','Path("/test")').replace('dir="/tmp"','dir=Path.cwd().parent')
Path("route48.py").write_text(s)
