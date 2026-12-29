# SPDX-License-Identifier: MIT
"""Offline review of UFS, SMMU children, memory interconnect and voters."""
from hashlib import sha256
from pathlib import Path
import sys
root=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(root/"dualboot/research/mapping"))
from suppliers import em,check,KNOWN,parse,cells,HC
base=root/"inputs/lab"
smmu="/soc/apps-smmu@15000000"
host="/soc/interconnect@1"
pins={"camcc_cliffs":"d3661d0fc762d96dbc2fcb355a19c9c3528043d7e7192c7d47f3230d05dcffeb",
      "dispcc_pineapple":"8e42c948bbdbe9700f9a79ac48d82d1e330184637365cbe6079a5f4567399382"}
def verify(n,mods):
    handles={a["phandle"]:p for p,a in n.items() if "phandle" in a}
    tb=sorted(k for k,v in n.items() if k.startswith(smmu+"/") and b"qcom,qsmmuv500-tbu\0" in v.get("compatible",b""))
    check(len(tb)==8 and handles[n[HC]["iommus"][:4]]==smmu,"SMMU")
    for k in tb+[HC]:
        icc=n[k]["interconnects"]
        check(handles[icc[8:12]]==host and cells(icc[12:16])==[512] and
              cells(n[handles[icc[:4]]]["#interconnect-cells"])==[1],"path")
    voter=n[host]["qcom,bcm-voters"]
    check(voter==n["/soc/interconnect@24100000"]["qcom,bcm-voters"] and len(voter)==24,"six voters")
    paths=[handles[voter[i:i+4]] for i in range(0,24,4)]
    check(paths==["/soc/rsc@17a00000/drv@2/bcm_voter","/soc/rsc@af20000/drv@0/bcm_voter"]+
          [f"/soc/rsc@add4000/drv@{i}/bcm_voter" for i in range(3)]+["/soc/bcm_voter@0"],"voter order")
    for k,name,idx in [(2,"camcc_cliffs",71),(1,"dispcc_pineapple",70)]:
        p=paths[k].split("/drv@")[0]
        clocks=n[p]["clocks"]
        clk=handles[clocks[:4]]
        alias=b"alias=of:N*T*C"+n[clk]["compatible"].split(b"\0")[0]+b"\0"
        check(len(clocks)==8 and list(cells(clocks[4:]))==[idx] and alias in mods[name],"clock input")
    return tb
if __name__=="__main__":
    k,a=em.inputs()
    files=em.module_files(a)
    mods={em.key(p):b for p,b in files.items() if p.endswith(".ko")}
    hard,uses,ex=em.read_modules(files)
    prior=em.pinned(base/"m37/map/virtual/list","e97f8079ce13b8070e75ef6837035aa7552edfea35c3c5d69d9583c879540023")
    original={r.split()[0] for r in prior.decode().splitlines()}
    for name,pin in pins.items():
        check(sha256(mods[name]).hexdigest()==pin and hard[name]=={"clk_qcom"} and
              not set(uses[name]).intersection({b"nvmem_cell_write",b"register_restart_handler"}),"driver")
    group=original|set(pins)
    check(len(group)==48 and em.closure(hard,group)==group,"closed")
    print("48 symbol check",em.check_group(group,hard,uses,ex,em.builtin(k)))
    for i,pin in enumerate(KNOWN):
        data=em.pinned(base/f"m30/review/trees/merged{i}.dtb",pin)
        tb=verify(parse(data),mods)
        print("tree",i,"UFS and",len(tb),"TBUs share MC, six voters, two clock suppliers")
    for p in tb:print(p)
    if sys.argv[1:]==["--stage"]:
        out=base/"m39/inputs"
        check(out.is_dir() and not out.is_symlink() and not list(out.iterdir()),"local staging")
        for name in pins:(out/(name+".ko")).write_bytes(mods[name])
        rows=prior+"".join(x+" "+y+"\n" for x,y in pins.items()).encode()
        (out/"ordered").write_bytes(rows)
        print("ordered",sha256(rows).hexdigest())
