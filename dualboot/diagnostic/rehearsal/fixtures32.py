# SPDX-License-Identifier: MIT
from pathlib import Path
import subprocess
from hashlib import sha256
from fixtures import BASE, KNOWN, pair, check, verify, reject, edit


def inspect(blob):
    data = subprocess.run(["./check32"],input=blob,check=True,stdout=subprocess.PIPE).stdout
    text,body = data.split(b"\n",1)
    mask,size,hw,pointers = (int(n,16) for n in text.split())
    check(size == len(body), "reported size")
    if size:
        check(mask == 65535, "incomplete comparison")
        verify(blob,body)
    return mask,size,hw,pointers


for i,pin in enumerate([BASE,*KNOWN]):
    label = "virt-base" if not i else "merged"+str(i-1)
    raw = Path("host/"+label+".dtb").read_bytes()
    check(sha256(raw).hexdigest() == pin, label)
    for w in (4,8):
        src = pair(raw,w)
        flags = inspect(src)
        print(label,w,*(hex(x) for x in flags))
        check(flags == (65535,len(src)+68,2047 if i else 1536,0xf00+w*17),label)
    if i:
        for node,key,value,bit in [("/soc/ufshc@1d84000","status",0,4),
                                   ("/soc/ufsphy_mem@1d80000","status",0,8),
                                   ("/soc/ufshc@1d84000","phys",0,128),
                                   ("/soc/ufsphy_mem@1d80000","#phy-cells",1,256)]:
            bad = edit(src,node,key,value)
            check(inspect(bad)[2] == (2047 ^ bit),"UFS detection")
for label,malformed in reject(Path("host/virt-base.dtb").read_bytes()):
    check(inspect(malformed)[1] == 0, label)
    print("REFUSE",label)
print("PASS 10 trees, 16 storage controls, 23 malformed inputs")
