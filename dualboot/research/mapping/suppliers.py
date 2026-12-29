# SPDX-License-Identifier: MIT
"""Build a report from the four reference DTs, the stock GKI and boot module lists.

This only inspects local files. Optional test data are for disconnected QEMU.
It neither installs nor loads any code into a host or tablet kernel.
"""
import hashlib
from pathlib import Path
import struct
import sys

root=Path(__file__).resolve().parents[3]
def check(ok, reason):
    if not ok:
        raise ValueError(reason)

for path,ref in [
    ("dualboot/research/mapping/early_modules.py","d6f36a7542a0bab0780860defda6ca006420bda1a6b27d4af11ed0ab5c3758ae"),
    ("dualboot/diagnostic/staging/references.py","d7251cb513a68474dfc0a2d32d915a0132dee17b279d56b73fedbb9a0f35e8f5")]:
    check(hashlib.sha256((root/path).read_bytes()).hexdigest()==ref,"source digest")
sys.path[:0]=[str(Path(__file__).parent),str(root/"dualboot/diagnostic/staging")]
import early_modules as em
from references import KNOWN,properties

HC="/soc/ufshc@1d84000"
PHY="/soc/ufsphy_mem@1d80000"
WIDTH={"clocks":"clock","phys":"phy","interconnects":"interconnect","iommus":"iommu",
       "reset-gpios":"gpio","resets":"reset","msi-parent":"msi","power-domains":"power-domain",
       "mboxes":"mbox","hwlocks":"hwlock"}
RPMH="/soc/rsc@17a00000"
NO_MODULE={b"fixed-clock",b"arm,psci-1.0",b"arm,gic-v3-its"}
TEXT={b"qcom,gdsc":"gdsc_regulator",b"qcom,rpmh-arc-regulator":"rpmh_regulator",
      b"qcom,rpmh-vrm-regulator":"rpmh_regulator"}

def parse(blob):
    nodes={}
    for path,k,v in properties(blob):
        check(k not in nodes.setdefault(path,{}),"duplicate")
        nodes[path][k]=v
    return nodes

def cells(raw):
    check(len(raw)%4==0,"width")
    return list(struct.unpack(">"+str(len(raw)//4)+"I",raw))

def graph(nodes):
    # Zero-argument clocks and controllers with multiple specifier cells
    # prevent treating every integer in a property as a phandle.
    handles={}
    for path,attrs in nodes.items():
        if "phandle" in attrs:
            h,=cells(attrs["phandle"])
            check(h not in handles and 0<h<0xffffffff,"phandle")
            handles[h]=path
    todo=[HC,PHY]
    seen=set()
    edges=[]
    for path in todo:
        if path in seen:
            continue
        seen.add(path)
        n=nodes[path]
        check(n.get("status",b"okay\0") in (b"ok\0",b"okay\0"),"disabled provider")
        if "compatible" not in n:
            todo.append(path.rpartition("/")[0])
        if path.startswith(RPMH+"/"):
            todo.append(RPMH)
        for key,data in n.items():
            if key not in WIDTH and not key.endswith("-supply"):
                continue
            raw=cells(data)
            check(raw and (key in WIDTH or len(raw)==1),"bad list")
            while raw:
                check(raw[0] in handles,"unresolved provider")
                dst=handles[raw[0]]
                size=0
                if key in WIDTH:
                    prop="#"+WIDTH[key]+"-cells"
                    check(prop in nodes[dst],"provider width")
                    size,=cells(nodes[dst][prop])
                check(0<=size<=4 and len(raw)>size,"truncated args")
                edges.append((path,key,dst,tuple(raw[1:1+size])))
                todo.append(dst)
                raw=raw[1+size:]
    for path in (HC,PHY):
        clocks=named(nodes[path]["clock-names"])
        check(len(clocks)==9==sum(p==path and k=="clocks" for p,k,*_ in edges),"clock list")
    check([d for p,k,d,_ in edges if p==HC and k=="phys"]==[PHY],"wrong PHY")
    check([d for p,k,d,_ in edges if p==PHY and k=="resets"]==[HC],"wrong reset owner")
    check(sum(p==HC and k=="interconnects" for p,k,*_ in edges)==4,"interconnect")
    return seen,sorted(edges)

def named(data):
    check(data.endswith(b"\0"),"string list")
    return data[:-1].split(b"\0")

def providers(nodes,seen,objects):
    aliases={}
    for name,b in objects.items():
        for tag in dict(em.sections(b))[b".modinfo"].split(b"\0"):
            if tag.startswith(b"alias=of:N*T*C") and not tag.endswith(b"C*"):
                aliases.setdefault(tag[14:],set()).add(name)
    result=set()
    for path in sorted(seen):
        if "compatible" not in nodes[path]:
            continue
        comp=named(nodes[path]["compatible"])[0]
        if comp in NO_MODULE:
            continue
        candidates=aliases.get(comp,set())
        if not candidates and comp in TEXT:
            # A compatible string in an ELF is weaker evidence than a driver alias.
            check(comp+b"\0" in objects[TEXT[comp]],"provider string")
            candidates={TEXT[comp]}
        check(len(candidates)==1,"not unique: "+comp.decode())
        result.update(candidates)
    return result

def order(edges,normal,group):
    listed=[]
    def add(k,active):
        check(k not in active and k in group,"load order")
        if k not in listed:
            for dep in sorted(edges[k],key=normal.index):
                add(dep,active|{k})
            listed.append(k)
    for k in normal:
        if k in group:
            add(k,set())
    check(len(listed)==len(group) and all(listed.index(x)<listed.index(k)
            for k in group for x in edges[k]),"incomplete")
    return listed

def run(folder,output=None):
    kernel,archive=em.inputs()
    files=em.module_files(archive)
    objects={em.key(n):b for n,b in files.items() if n.endswith(".ko")}
    hard,uses,exports=em.read_modules(files)
    base=em.closure(hard,["ufs_qcom"])
    check(len(base)==27 and "phy_qcom_ufs_qmp_v4_pineapple" not in base,"base")
    reference=None
    for i,pin in enumerate(KNOWN):
        nodes=parse(em.pinned(folder/f"merged{i}.dtb",pin))
        seen,edges=graph(nodes)
        names=providers(nodes,seen,objects)
        if reference is None:
            reference=seen,edges,names
        check(reference==(seen,edges,names),"different tree wiring")
        print("tree",i,"nodes",len(seen),"references",len(edges),"providers",len(names))
    for path,key,value in [(PHY,"status",b"disabled\0"),(HC,"clocks",nodes[HC]["clocks"][:-4]),
                            (HC,"vcc-supply",bytes(4)),(PHY,"#phy-cells",bytes.fromhex("00000002")),
                            (HC,"interconnects",nodes[HC]["interconnects"][:-8])]:
        try:graph({**nodes,path:{**nodes[path],key:value}})
        except ValueError as e:print("PASS rejected",key,str(e))
        else:raise ValueError("negative control")
    pre={n:set(deps) for n,deps in hard.items()}
    group=em.closure(hard,names)
    check(len(group)==44 and base<=group,"closure")
    missing=[]
    for line in files["modules.softdep"].decode().splitlines():
        if not line.startswith("softdep "):continue
        _,who,*deps=line.split()
        who=em.key(who)
        if who not in group:continue
        check(len(deps)==2 and deps[0]=="pre:","softdep shape")
        dep=em.key(deps[1])
        if dep not in objects:
            missing.append((who,dep))
            continue
        check(dep in hard,"not a normal module")
        pre[who].add(dep)
    check(missing==[("pinctrl_cliffs","qcom_tlmm_vm_irqchip")],"unexpected softdep")
    final=em.closure(pre,names)
    check(final-group=={"qcom_hwspinlock","qcom_pdc"} and not final&{"ufs_ffu","qcom_reboot_reason"},
          "unexpected extras")
    stats=em.check_group(final,hard,uses,exports,em.builtin(kernel))
    check(stats==(46,1018,2253,181),"module symbols")
    restart={n for n in final if b"register_restart_handler" in uses[n]}
    check(restart=={"pinctrl_msm","qcom_scm"},"restart")
    print("candidates",*sorted(names))
    print("hard=27 with-providers=44 with-soft=46 missing-soft="+str(missing),"restart="+str(sorted(restart)))
    print("symbol references",stats[2]+stats[3],"distinct",stats[1])
    sequence=order(pre,list(hard),final)
    print("PASS",len(sequence),"vendor bytes",sum(len(objects[n]) for n in sequence))
    if output:
        dest=root/"inputs/lab/m37/map/virtual"
        check(dest==output.resolve() and not output.exists(),"private QEMU outputs only")
        dest.mkdir(mode=0o700)
        for n in sequence:
            with (dest/(n+".ko")).open("xb") as f:f.write(objects[n])
        (dest/"list").write_text("".join(f"{n} {hashlib.sha256(objects[n]).hexdigest()}\n" for n in sequence))

if __name__=="__main__":
    check(len(sys.argv) in (2,3),"reference directory [private virtual staging directory]")
    run(*(Path(x) for x in sys.argv[1:]))
