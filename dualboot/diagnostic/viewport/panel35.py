# SPDX-License-Identifier: MIT
"""#M35. Compare single bank, adjacent banks, holes and malformed inputs in the lab."""
from hashlib import sha256
from pathlib import Path
import sys

cases = {"whole":(0x77f,255,255), "adjacent":(0x75f,255,255), "hole":(0x75f,255,255),
         "partial":(0x75f,255,0), "collision":(0x75f,255,0), "otherid":(0x77f,255,0),
         "oldchip":(0x7ff,255,0), "wrongmethod":(0x77f,253,0), "conflict":(0x76f,255,0),
         "unknown":(0x75f,255,0), "reversed":(0x75f,255,255)}
label=sys.argv[1]
if label not in cases or not Path("/.dockerenv").is_file():
    raise ValueError("virtual lab only")
s=Path("mixed35.py").read_bytes()
if sha256(s).hexdigest()!="a69411916c1f20f70a4e24a576a373c183d684e7cc4a65e913428faf41170a83":
    raise ValueError("lab version")
s=s.decode()
def change(old,new):
    global s
    if s.count(old)!=1:
        raise ValueError(old)
    s=s.replace(old,new)


change("        buf = bytearray(tree.read_bytes()",'''        def add(node, key, kind, *args):
            subprocess.run(["/usr/bin/fdtput","-p","-t",kind,tree,node,key,*args],check=True)
        add("/","compatible","s","qcom,cliffs" if variant=="oldchip" else "qcom,cliffsp")
        add("/","model","s","Qualcomm Technologies, Inc. CliffsP SoC")
        add("/","qcom,msm-id","x","283" if variant=="otherid" else "282","10000")
        add("/","qcom,board-id","x","0","0")
        add("/memory","device_type","s","memory")
        add("/memory","reg","x",*(f"{v:x}" for a,b in banks35 for v in (0,a,0,b-a)))
        splash="/reserved-memory/splash_region"
        add(splash,"reg","x","0","e3940000","0","2000000" if variant=="crop" else "2b00000")
        add(splash,"label","s","cont_splash_region")
        add("/soc/psci","compatible","s","arm,psci-1.0")
        add("/soc/psci","method","s","hvc" if variant=="wrongmethod" else "smc")
        add("/reserved-memory/ramoops_region","reg","x","0","a7000000","0","400000")
        add("/reserved-memory/ramoops_region","compatible","s","ramoops")
        if variant=="reusable": add(splash,"reusable","x")
        if variant=="old": add("/duplicate","compatible","s","pmem-region")
        if variant=="conflict": add("/reserved-memory/other","reg","x","0","e4200000","0","200000")
        if variant=="uefi": add("/chosen","linux,uefi-mmap-size","x","88")
        buf = bytearray(tree.read_bytes()''')
banks=[(0x80000000,0x100000000)]
if label in ("adjacent","reversed","collision","partial"):
    banks=[(0x80000000,0xe4200000),(0xe4200000+{"collision":-4096,"partial":4096}.get(label,0),0x100000000)]
    if label=="reversed":banks.reverse()
if label=="hole":
    banks=[(0x80000000,0xe3940000),(0xe6440000,0x100000000)]
if label=="unknown":
    banks=[(0x80000000,0xe0000000)]
count=(12<<32) + ((3 if label=="conflict" else 2)<<16) + len(banks)
total=sum(b-a for a,b in banks)
change('f"({flags}, 12 << 32, 0, 423628800)"', repr(str((0xff63,count,total,423628800))))
change('        (root/"observe.py").write_text(s)', '''        s=swap(s,"require(not view34[2] or",f'require(view34=={expected_view}, "panel mask")\\n            require(not view34[2] or')
        (root/"observe.py").write_text(s)''')
change('base/("v-"+label)','base/("panel-"+variant)')
change('run(sys.argv[1], sys.stdin.buffer.read(22334551))','run("valid33",sys.stdin.buffer.read(22334551))')
exec(compile(s,"mixed35-in-lab.py","exec"),{"banks35":banks,"variant":label,"expected_view":cases[label],"__name__":"__main__"})
