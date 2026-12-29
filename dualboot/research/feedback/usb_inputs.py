# SPDX-License-Identifier: MIT
"""Inspect local stock module metadata and DT references without loading a module."""
from pathlib import Path
import gzip
import struct
import sys

base=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(base/"research/mapping"),str(base/"diagnostic/staging")]
import early_modules as e
from references import KNOWN,properties

CONTROLLER="/soc/ssusb@a600000"
CORE=CONTROLLER+"/dwc3@a600000"
HS="/soc/hsphy@88e3000"
SS="/soc/ssphy@88e8000"
REPEATER="/soc/qcom,spmi@c42d000/qcom,pm7550ba@7/eusb2-repeater@fd00"
EXT="/soc/qcom,msm-eud@88e0000"
EXPECTED={CONTROLLER:"dwc3_msm", HS:"phy_msm_snps_eusb2", SS:"phy_msm_ssusb_qmp",
          REPEATER:"repeater_qti_pmic_eusb2", EXT:"eud"}


def topology(tree, aliases):
    for path,name in EXPECTED.items():
        node=tree[path]
        e.require(node.get("status",b"ok\0") in (b"ok\0",b"okay\0"),"inactive path")
        e.require(aliases.get(node["compatible"])=={name},"inconsistent driver")
        tag=node["phandle"]
        e.require(len(tag)==4 and tag not in (bytes(4),b"\xff"*4) and
                  sum(v.get("phandle")==tag for v in tree.values())==1,"phandle")
    e.require(tree[CORE]["usb-phy"]==tree[HS]["phandle"]+tree[SS]["phandle"],"PHY link")
    e.require(tree[CORE]["dr_mode"]==b"otg\0" and tree[CORE]["compatible"]==b"snps,dwc3\0"
              and tree[CORE].get("status",b"ok\0") in (b"ok\0",b"okay\0"),"USB core")
    e.require(tree[HS]["usb-repeater"]==tree[REPEATER]["phandle"] and
              tree[CONTROLLER]["extcon"]==tree[EXT]["phandle"],"auxiliary link")


def audit(folder):
    kernel,v=e.inputs()
    config=gzip.decompress(kernel.split(b"IKCFG_ST",1)[1].split(b"IKCFG_ED",1)[0])
    e.require(e.sha256(config).hexdigest()=="ccc281ef6c620854ab4292fb312cb44e211741d620d08e839a28f183ecec4b54","config")
    for name in ("USB_CONFIGFS_ACM","USB_CONFIGFS","USB_DWC3","USB_GADGET","USB_DWC3_DUAL_ROLE"):
        e.require(("CONFIG_"+name+"=y").encode() in config.splitlines(),"GKI USB")
    fs=e.module_files(v)
    normal={e.key(x) for x in fs["modules.load"].decode().splitlines()}
    recovery={e.key(x) for x in fs["modules.load.recovery"].decode().splitlines()}
    blocked={e.key(x.split()[1]) for x in fs["modules.blocklist"].decode().splitlines() if x.startswith("blocklist ")}
    by_file={e.key(r.split(":")[0]):{e.key(q) for q in r.split(":")[1].split()}
             for r in fs["modules.dep"].decode().splitlines()}
    objects={e.key(n):v for n,v in fs.items() if n.endswith(".ko")}
    e.require(len(objects)==347 and set(objects)==set(by_file),"module inventory")
    aliases,requests,versions,graph,soft={},{},{},{},{}
    for name,buf in objects.items():
        info=dict(e.sections(buf))[b".modinfo"].split(b"\0")
        for row in info:
            if row.startswith(b"alias=of:N*T*C"):
                aliases.setdefault(row[len(b"alias=of:N*T*C"):]+b"\0",set()).add(name)
        dep,=[s[8:] for s in info if s.startswith(b"depends=")]
        graph[name]={e.key(n) for n in dep.decode().split(",") if n}
        soft[name]=[s[8:].decode() for s in info if s.startswith(b"softdep=")]
    for idx,pin in enumerate(KNOWN):
        tree={}
        raw=e.pinned(folder/f"merged{idx}.dtb",pin)
        for path,k,v in properties(raw):
            props=tree.setdefault(path,{})
            e.require(k not in props,"duplicate property")
            props[k]=v
        topology(tree,aliases)
        for path,field in [(HS,"usb-repeater"),(CORE,"usb-phy"),(CONTROLLER,"extcon"),(SS,"status")]:
            modified={**tree,path:{**tree[path],field:b"disabled\0"}}
            try:
                topology(modified,aliases)
            except ValueError:
                continue
            raise ValueError("bad topology accepted")
    print("PASS",len(KNOWN),"reference trees, controller, two PHYs, repeater and extcon, 16 rejections")
    seeds=set(EXPECTED.values())
    required=e.closure(graph,seeds)
    e.require(required==e.closure(by_file,seeds) and not seeds.intersection(normal),"hard dependencies")
    candidates=set(required)
    seen=set()
    while candidates-seen:
        k=sorted(candidates-seen)[0]
        seen.add(k)
        rows=[r.split(None,2)[2] for r in fs["modules.softdep"].decode().splitlines()
              if r.startswith("softdep ") and e.key(r.split()[1])==k]
        e.require(rows==soft[k],"soft metadata")
        for row in rows:
            e.require(row.startswith("pre: ") and row.count(":")==1,"unsupported order")
            extra={e.key(x) for x in row[5:].split()}
            print(k,"pre",sorted(extra),"missing",sorted(extra-set(graph)))
            candidates.update(e.closure(graph,extra&set(graph)))
    for name in candidates:
        records=list(e.sections(objects[name]))
        versions[name]=e.exports(records)
        data=dict(records)[b"__versions"]
        requests[name]={sym.split(b"\0")[0]:crc for crc,sym in struct.iter_unpack("<Q56s",data)}
        e.require(data and len(requests[name])*64==len(data),"version table")
        e.require(e.closure(graph,[name])==e.closure(by_file,[name]),"dependency agreement")
    for label,names in [("hard",required),("including available pre",candidates)]:
        e.require(not (names&blocked) and not (names-recovery),"missing or blocked")
        print(label,"overlap normal",len(names&normal),"outside",len(names-normal),"recovery",len(names&recovery),
              "UFS controller",int("ufs_qcom" in names))
        print("modules, symbols, kernel refs, module refs",e.check_group(names,graph,requests,versions,e.builtin(kernel)))
    print([s for s in config.decode().splitlines() if any(x in s for x in ("NOP_USB_XCEIV","PHY_QCOM_USB","PHY_MSM","QCOM_HWSPINLOCK"))])


if __name__=="__main__":
    audit(Path(sys.argv[1]))
