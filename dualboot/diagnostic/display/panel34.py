# SPDX-License-Identifier: MIT
"""Add a simulated splash reservation, RAM bank and reboot description to valid33."""
from hashlib import sha256
from pathlib import Path
import sys

cases={"ready":(2047,255,255), "crop":(2045,255,0), "old":(1983,255,0),
       "overlap":(2031,255,0),"method":(2047,253,0),"uefi":(2047,239,0),
       "reusable":(2039,255,0),"outside":(2015,255,0)}
label=sys.argv[1]
if label not in cases or not Path("/.dockerenv").is_file():
    raise ValueError("virtual lab only")
s=Path("mixed34.py").read_bytes()
if sha256(s).hexdigest()!="a729a7741d1aef8a3a9a1cac2b1c7b33902c51ce27262200ae3d2a17c5d00f6b":
    raise ValueError("lab version")
s=s.decode()
def change(old,new):
    global s
    if s.count(old)!=1:
        raise ValueError(old)
    s=s.replace(old,new)


change("        buf = bytearray(tree.read_bytes()",'''        def add(node, key, kind, *args):
            subprocess.run(["/usr/bin/fdtput","-p","-t",kind,tree,node,key,*args],check=True)
        add("/","compatible","s","qcom,cliffs")
        add("/memory","device_type","s","memory")
        add("/memory","reg","x","0","80000000","0","60000000" if variant=="outside" else "80000000")
        splash="/reserved-memory/splash_region"
        add(splash,"reg","x","0","e3940000","0","2000000" if variant=="crop" else "2b00000")
        add(splash,"label","s","cont_splash_region")
        add("/soc/psci","compatible","s","arm,psci-1.0")
        add("/soc/psci","method","s","hvc" if variant=="method" else "smc")
        add("/reserved-memory/ramoops_region","reg","x","0","a7000000","0","400000")
        add("/reserved-memory/ramoops_region","compatible","s","ramoops")
        if variant=="reusable": add(splash,"reusable","x")
        if variant=="old": add("/duplicate","compatible","s","pmem-region")
        if variant=="overlap": add("/reserved-memory/other","reg","x","0","e4200000","0","200000")
        if variant=="uefi": add("/chosen","linux,uefi-mmap-size","x","88")
        buf = bytearray(tree.read_bytes()''')
count=(12<<32) + ((3 if label=="overlap" else 2)<<16) + 1
total=0x60000000 if label=="outside" else 0x80000000
change('f"({flags}, 12 << 32, 0, 423628800)"', repr(str((0xff63,count,total,423628800))))
change('        (root/"observe.py").write_text(s)', '''        s=swap(s,"require(not view34[2] or",f'require(view34=={expected_view}, "panel mask")\\n            require(not view34[2] or')
        (root/"observe.py").write_text(s)''')
change('base/("v-"+label)','base/("panel-"+variant)')
change('run(sys.argv[1], sys.stdin.buffer.read(22334551))','run("valid33",sys.stdin.buffer.read(22334551))')
exec(compile(s,"mixed34-in-lab.py","exec"),{"variant":label,"expected_view":cases[label],"__name__":"__main__"})
